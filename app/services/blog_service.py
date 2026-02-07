"""
Memoria — Blog Service
CRUD operations against Supabase for posts and images.
"""

import functools
import logging
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from flask import current_app
from markdown_it import MarkdownIt

from ..utils.sanitizer import sanitize_html
from ..utils.security import slugify

logger = logging.getLogger(__name__)

# Markdown renderer with common plugins
_md = MarkdownIt("commonmark", {"html": False, "typographer": True}).enable(
    ["table", "strikethrough"]
)

# Thread-local Supabase client cache
import threading
_local = threading.local()


class SupabaseUnavailable(Exception):
    """Raised when Supabase cannot be reached."""


def get_supabase():
    """Get or initialize the Supabase client (thread-safe)."""
    client = getattr(_local, "supabase_client", None)
    if client is not None:
        return client

    from supabase import create_client

    url = current_app.config["SUPABASE_URL"]
    key = current_app.config["SUPABASE_KEY"]

    if not url or not key:
        raise SupabaseUnavailable("SUPABASE_URL and SUPABASE_KEY must be set")

    _local.supabase_client = create_client(url, key)
    return _local.supabase_client


def _supabase_safe(default_factory):
    """
    Decorator that catches Supabase / network errors and returns a
    safe default value so the app can render empty-state pages instead
    of crashing with HTTP 500.
    """

    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            try:
                return fn(*args, **kwargs)
            except SupabaseUnavailable:
                logger.warning(
                    "Supabase not configured — %s returning default", fn.__name__
                )
                return default_factory()
            except Exception as exc:
                # Catch httpx / network / DNS errors
                exc_name = type(exc).__name__
                if any(
                    keyword in exc_name
                    for keyword in ("Connect", "Timeout", "Network", "DNS")
                ) or "Name or service not known" in str(exc):
                    logger.warning(
                        "Supabase unreachable (%s) — %s returning default",
                        exc,
                        fn.__name__,
                    )
                    # Clear the stale client so a fresh one is created
                    # when the config is corrected.
                    _local.supabase_client = None
                    return default_factory()
                raise

        return wrapper

    return decorator


def render_markdown(markdown_text: str) -> str:
    """Convert Markdown to sanitized HTML."""
    raw_html = _md.render(markdown_text)
    return sanitize_html(raw_html)


# ─── Posts CRUD ───────────────────────────────────────────


def create_post(
    title: str,
    markdown_content: str,
    excerpt: str = "",
    tags: list[str] = None,
    meta_description: str = "",
    og_image_url: str = "",
    source_pdf_path: str = "",
    status: str = "draft",
) -> dict:
    """Create a new blog post."""
    sb = get_supabase()
    now = datetime.now(timezone.utc).isoformat()
    slug = slugify(title)

    # Ensure unique slug
    slug = _ensure_unique_slug(sb, slug)

    html_content = render_markdown(markdown_content)

    data = {
        "id": str(uuid4()),
        "title": title,
        "slug": slug,
        "markdown_content": markdown_content,
        "html_content": html_content,
        "excerpt": excerpt[:300] if excerpt else "",
        "status": status,
        "tags": tags or [],
        "meta_description": meta_description[:160] if meta_description else "",
        "og_image_url": og_image_url,
        "source_pdf_path": source_pdf_path,
        "created_at": now,
        "updated_at": now,
        "published_at": now if status == "published" else None,
    }

    result = sb.table("posts").insert(data).execute()
    logger.info("Post created: %s (slug=%s)", title, slug)
    return result.data[0] if result.data else data


def update_post(post_id: str, updates: dict) -> dict:
    """Update an existing post."""
    sb = get_supabase()

    # Re-render HTML if markdown changed
    if "markdown_content" in updates:
        updates["html_content"] = render_markdown(updates["markdown_content"])

    # Update slug if title changed
    if "title" in updates and "slug" not in updates:
        updates["slug"] = slugify(updates["title"])
        updates["slug"] = _ensure_unique_slug(sb, updates["slug"], exclude_id=post_id)

    # Set published_at if transitioning to published
    if updates.get("status") == "published":
        existing = sb.table("posts").select("published_at").eq("id", post_id).single().execute()
        if existing.data and not existing.data.get("published_at"):
            updates["published_at"] = datetime.now(timezone.utc).isoformat()

    updates["updated_at"] = datetime.now(timezone.utc).isoformat()

    result = sb.table("posts").update(updates).eq("id", post_id).execute()
    logger.info("Post updated: %s", post_id)
    return result.data[0] if result.data else updates


@_supabase_safe(lambda: None)
def get_post(post_id: str) -> Optional[dict]:
    """Get a post by ID."""
    sb = get_supabase()
    result = sb.table("posts").select("*").eq("id", post_id).maybe_single().execute()
    return result.data


@_supabase_safe(lambda: None)
def get_post_by_slug(slug: str) -> Optional[dict]:
    """Get a post by slug."""
    sb = get_supabase()
    result = sb.table("posts").select("*").eq("slug", slug).maybe_single().execute()
    return result.data


@_supabase_safe(lambda: {"posts": [], "total": 0, "page": 1, "per_page": 12})
def list_posts(
    status: Optional[str] = None,
    tag: Optional[str] = None,
    search: Optional[str] = None,
    page: int = 1,
    per_page: int = 12,
    sort: str = "created_at",
    order: str = "desc",
) -> dict:
    """List posts with filtering, search, and pagination."""
    sb = get_supabase()
    query = sb.table("posts").select("*", count="exact")

    if status:
        query = query.eq("status", status)

    if tag:
        query = query.contains("tags", [tag])

    if search:
        query = query.or_(
            f"title.ilike.%{search}%,excerpt.ilike.%{search}%,markdown_content.ilike.%{search}%"
        )

    # Pagination
    start = (page - 1) * per_page
    end = start + per_page - 1

    query = query.order(sort, desc=(order == "desc")).range(start, end)

    result = query.execute()

    return {
        "posts": result.data or [],
        "total": result.count or 0,
        "page": page,
        "per_page": per_page,
    }


@_supabase_safe(lambda: False)
def delete_post(post_id: str) -> bool:
    """Delete a post and its associated images."""
    sb = get_supabase()

    # Delete associated images from storage
    images = list_post_images(post_id)
    for img in images:
        try:
            sb.storage.from_("blog-images").remove([img["storage_path"]])
        except Exception:
            pass

    # Delete image records
    sb.table("images").delete().eq("post_id", post_id).execute()

    # Delete post
    sb.table("posts").delete().eq("id", post_id).execute()
    logger.info("Post deleted: %s", post_id)
    return True


# ─── Images CRUD ─────────────────────────────────────────


def create_image_record(
    post_id: str,
    storage_path: str,
    public_url: str,
    caption: str = "",
    alt_text: str = "",
    source_page_number: int = 0,
) -> dict:
    """Create an image record linked to a post."""
    sb = get_supabase()
    now = datetime.now(timezone.utc).isoformat()

    data = {
        "id": str(uuid4()),
        "post_id": post_id,
        "storage_path": storage_path,
        "public_url": public_url,
        "caption": caption[:500] if caption else "",
        "alt_text": alt_text[:200] if alt_text else "",
        "source_page_number": source_page_number,
        "created_at": now,
    }

    result = sb.table("images").insert(data).execute()
    return result.data[0] if result.data else data


@_supabase_safe(lambda: [])
def list_post_images(post_id: str) -> list[dict]:
    """List all images for a post."""
    sb = get_supabase()
    result = (
        sb.table("images")
        .select("*")
        .eq("post_id", post_id)
        .order("source_page_number")
        .execute()
    )
    return result.data or []


@_supabase_safe(lambda: False)
def delete_image(image_id: str) -> bool:
    """Delete an image record and its storage file."""
    sb = get_supabase()
    img = sb.table("images").select("*").eq("id", image_id).maybe_single().execute()
    if img.data:
        try:
            sb.storage.from_("blog-images").remove([img.data["storage_path"]])
        except Exception:
            pass
        sb.table("images").delete().eq("id", image_id).execute()
    return True


# ─── Tags ────────────────────────────────────────────────


@_supabase_safe(lambda: [])
def list_all_tags() -> list[dict]:
    """Get all unique tags with their post counts."""
    sb = get_supabase()
    result = (
        sb.table("posts")
        .select("tags")
        .eq("status", "published")
        .execute()
    )

    tag_counts = {}
    for row in result.data or []:
        for tag in row.get("tags", []):
            tag_counts[tag] = tag_counts.get(tag, 0) + 1

    return [
        {"name": tag, "count": count}
        for tag, count in sorted(tag_counts.items(), key=lambda x: -x[1])
    ]


# ─── Helpers ─────────────────────────────────────────────


def _ensure_unique_slug(sb, slug: str, exclude_id: str = None) -> str:
    """Ensure a slug is unique, appending a suffix if needed."""
    original_slug = slug
    counter = 1

    while True:
        query = sb.table("posts").select("id").eq("slug", slug)
        if exclude_id:
            query = query.neq("id", exclude_id)
        result = query.maybe_single().execute()

        if not result.data:
            return slug

        slug = f"{original_slug}-{counter}"
        counter += 1
