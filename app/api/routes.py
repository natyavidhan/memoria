"""
Memoria — Public REST API.
Exposes blog data for consumption by external applications.
"""

import logging

from flask import Blueprint, current_app, jsonify, request, Response

from app import limiter
from app.utils.security import login_required

logger = logging.getLogger(__name__)

api_bp = Blueprint("api", __name__, url_prefix="/api")


# ─── Helper ──────────────────────────────────────────────


def _envelope(data, meta=None):
    """Standard JSON response envelope."""
    body = {"data": data}
    if meta:
        body["meta"] = meta
    return jsonify(body)


def _error(message: str, status: int = 400):
    return jsonify({"error": message}), status


# ─── Posts ───────────────────────────────────────────────


@api_bp.route("/posts", methods=["GET"])
def list_posts():
    """List published posts with pagination, filtering, search."""
    from app.services.blog_service import list_posts as svc_list

    page = request.args.get("page", 1, type=int)
    per_page = min(request.args.get("per_page", 12, type=int), 100)
    tag = request.args.get("tag", "").strip() or None
    search = request.args.get("q", "").strip() or None
    sort = request.args.get("sort", "created_at")
    order = request.args.get("order", "desc")

    # Public API only shows published posts
    result = svc_list(
        status="published",
        tag=tag,
        search=search,
        page=page,
        per_page=per_page,
        sort=sort,
        order=order,
    )

    # Strip heavy fields for listing
    posts_lite = []
    for p in result["posts"]:
        posts_lite.append(
            {
                "id": p["id"],
                "title": p["title"],
                "slug": p["slug"],
                "excerpt": p.get("excerpt", ""),
                "tags": p.get("tags", []),
                "og_image_url": p.get("og_image_url", ""),
                "created_at": p.get("created_at"),
                "published_at": p.get("published_at"),
                "updated_at": p.get("updated_at"),
            }
        )

    return _envelope(
        posts_lite,
        {
            "page": result["page"],
            "per_page": result["per_page"],
            "total": result["total"],
        },
    )


@api_bp.route("/posts/<slug>", methods=["GET"])
def get_post(slug):
    """Get a single published post by slug (includes full content + SEO)."""
    from app.services.blog_service import get_post_by_slug, list_post_images
    from app.services.seo_service import generate_post_seo

    post = get_post_by_slug(slug)
    if not post or post.get("status") != "published":
        return _error("Post not found", 404)

    images = list_post_images(post["id"])
    seo = generate_post_seo(post)

    return _envelope(
        {
            **post,
            "images": images,
            "seo": seo,
        }
    )


@api_bp.route("/posts", methods=["POST"])
@login_required
def create_post():
    """Create a new post (admin only)."""
    from app.services.blog_service import create_post as svc_create

    data = request.get_json(silent=True)
    if not data:
        return _error("JSON body required")

    title = data.get("title", "").strip()
    if not title:
        return _error("Title is required")

    post = svc_create(
        title=title,
        markdown_content=data.get("markdown_content", ""),
        excerpt=data.get("excerpt", ""),
        tags=data.get("tags", []),
        meta_description=data.get("meta_description", ""),
        og_image_url=data.get("og_image_url", ""),
        status=data.get("status", "draft"),
    )

    return _envelope(post), 201


@api_bp.route("/posts/<post_id>", methods=["PUT"])
@login_required
def update_post(post_id):
    """Update a post (admin only)."""
    from app.services.blog_service import update_post as svc_update

    data = request.get_json(silent=True)
    if not data:
        return _error("JSON body required")

    # Only allow safe fields
    allowed_fields = {
        "title",
        "slug",
        "markdown_content",
        "excerpt",
        "tags",
        "meta_description",
        "og_image_url",
        "status",
    }
    updates = {k: v for k, v in data.items() if k in allowed_fields}

    if not updates:
        return _error("No valid fields to update")

    post = svc_update(post_id, updates)
    return _envelope(post)


@api_bp.route("/posts/<post_id>", methods=["DELETE"])
@login_required
def delete_post(post_id):
    """Delete a post (admin only)."""
    from app.services.blog_service import delete_post as svc_delete

    svc_delete(post_id)
    return _envelope({"deleted": True})


# ─── Images ──────────────────────────────────────────────


@api_bp.route("/posts/<post_id>/images", methods=["GET"])
def list_images(post_id):
    """List images for a post."""
    from app.services.blog_service import list_post_images

    images = list_post_images(post_id)
    return _envelope(images)


@api_bp.route("/posts/<post_id>/images", methods=["POST"])
@login_required
def upload_image(post_id):
    """Upload an image for a post (admin only)."""
    from app.services.blog_service import get_post, create_image_record
    from app.services.image_service import upload_user_image
    from app.utils.security import validate_image

    post = get_post(post_id)
    if not post:
        return _error("Post not found", 404)

    file = request.files.get("image")
    safe_name, error = validate_image(file)
    if error:
        return _error(error)

    file_bytes = file.read()
    result = upload_user_image(file_bytes, safe_name, post["slug"])

    if not result:
        return _error("Upload failed", 500)

    record = create_image_record(
        post_id=post_id,
        storage_path=result.get("storage_path", ""),
        public_url=result["public_url"],
        caption=result.get("caption", ""),
        alt_text=result.get("alt_text", ""),
    )

    return _envelope(record), 201


@api_bp.route("/images/<image_id>", methods=["DELETE"])
@login_required
def delete_image(image_id):
    """Delete an image (admin only)."""
    from app.services.blog_service import delete_image as svc_delete

    svc_delete(image_id)
    return _envelope({"deleted": True})


# ─── Tags ────────────────────────────────────────────────


@api_bp.route("/tags", methods=["GET"])
def list_tags():
    """List all tags with post counts."""
    from app.services.blog_service import list_all_tags

    tags = list_all_tags()
    return _envelope(tags)


# ─── Search ──────────────────────────────────────────────


@api_bp.route("/search", methods=["GET"])
@limiter.limit("30 per minute")
def search():
    """Full-text search across posts."""
    from app.services.blog_service import list_posts as svc_list

    q = request.args.get("q", "").strip()
    if not q or len(q) < 2:
        return _error("Query must be at least 2 characters")

    page = request.args.get("page", 1, type=int)
    per_page = min(request.args.get("per_page", 12, type=int), 50)

    result = svc_list(
        status="published",
        search=q,
        page=page,
        per_page=per_page,
    )

    return _envelope(
        result["posts"],
        {
            "query": q,
            "page": result["page"],
            "per_page": result["per_page"],
            "total": result["total"],
        },
    )


# ─── SEO Endpoints ───────────────────────────────────────


@api_bp.route("/seo/<slug>", methods=["GET"])
def get_seo(slug):
    """Get SEO metadata for a post."""
    from app.services.blog_service import get_post_by_slug
    from app.services.seo_service import generate_post_seo

    post = get_post_by_slug(slug)
    if not post or post.get("status") != "published":
        return _error("Post not found", 404)

    seo = generate_post_seo(post)
    return _envelope(seo)


@api_bp.route("/sitemap.xml", methods=["GET"])
def sitemap():
    """Auto-generated XML sitemap."""
    from app.services.seo_service import generate_sitemap_xml

    xml = generate_sitemap_xml()
    return Response(xml, mimetype="application/xml")


@api_bp.route("/feed/rss", methods=["GET"])
def rss_feed():
    """RSS 2.0 feed."""
    from app.services.seo_service import generate_rss_feed

    rss = generate_rss_feed()
    return Response(rss, mimetype="application/rss+xml")


# ─── Upload / Processing (API variant) ───────────────────


@api_bp.route("/upload", methods=["POST"])
@login_required
@limiter.limit("5 per minute")
def upload_pdf():
    """Upload a PDF for processing. Returns a task_id to poll."""
    from app.admin.routes import _executor, _tasks, _process_pdf_task
    from app.utils.security import validate_pdf
    import uuid

    file = request.files.get("pdf")
    safe_name, error = validate_pdf(file)
    if error:
        return _error(error)

    file_bytes = file.read()
    task_id = str(uuid.uuid4())

    _tasks[task_id] = {
        "status": "processing",
        "message": "Starting PDF extraction...",
        "post_id": None,
    }

    from flask import current_app

    app = current_app._get_current_object()
    _executor.submit(_process_pdf_task, app, task_id, file_bytes, safe_name)

    return _envelope({"task_id": task_id}), 202


@api_bp.route("/upload/<task_id>/status", methods=["GET"])
@login_required
def upload_status(task_id):
    """Poll processing status."""
    from app.admin.routes import _tasks

    task = _tasks.get(task_id)
    if not task:
        return _error("Task not found", 404)
    return _envelope(task)


# ─── AI Reformat ─────────────────────────────────────────


@api_bp.route("/posts/<post_id>/reformat", methods=["POST"])
@login_required
@limiter.limit("5 per minute")
def reformat_post(post_id):
    """Reformat a post's markdown using AI (preserves original text)."""
    from app.services.blog_service import get_post, update_post
    from app.services.ai_writer import format_document_to_markdown, generate_metadata
    from app.services.pdf_processor import ContentNode

    post = get_post(post_id)
    if not post:
        return _error("Post not found", 404)

    markdown = post.get("markdown_content", "")
    if not markdown.strip():
        return _error("Post has no content to reformat")

    try:
        # Build content nodes from existing markdown paragraphs
        lines = markdown.split("\n")
        nodes = []
        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith("#"):
                level = len(stripped) - len(stripped.lstrip("#"))
                nodes.append(ContentNode(
                    type="heading", content=stripped.lstrip("# "), level=min(level, 6)
                ))
            elif stripped.startswith(("- ", "* ", "1.")):
                nodes.append(ContentNode(type="list", content=stripped))
            elif stripped.startswith("|"):
                nodes.append(ContentNode(type="table", content=stripped))
            else:
                nodes.append(ContentNode(type="paragraph", content=stripped))

        # Get existing images for the post
        from app.services.blog_service import list_post_images
        images = list_post_images(post_id)
        images_meta = [
            {"public_url": img.get("public_url", ""),
             "caption": img.get("caption", ""),
             "alt_text": img.get("alt_text", ""),
             "context": "", "page": 0}
            for img in images
        ]

        new_markdown = format_document_to_markdown(nodes, images_meta)

        # Regenerate metadata
        meta = generate_metadata(new_markdown)

        updates = {"markdown_content": new_markdown}
        if meta.get("excerpt"):
            updates["excerpt"] = meta["excerpt"]
        if meta.get("meta_description"):
            updates["meta_description"] = meta["meta_description"]
        if meta.get("tags"):
            updates["tags"] = meta["tags"]

        updated = update_post(post_id, updates)

        return _envelope({
            "markdown_content": new_markdown,
            "excerpt": updates.get("excerpt", ""),
            "meta_description": updates.get("meta_description", ""),
            "tags": updates.get("tags", []),
        })

    except Exception as e:
        logger.exception("AI reformat failed for post %s", post_id)
        return _error(f"Reformat failed: {str(e)}", 500)
