"""
Memoria — Public blog routes.
Server-side rendered blog pages with SEO.
"""

import json
import math
import logging

from flask import (
    Blueprint,
    abort,
    current_app,
    render_template,
    request,
    Response,
)

logger = logging.getLogger(__name__)

blog_bp = Blueprint("blog", __name__, url_prefix="")


@blog_bp.route("/")
def index():
    """Blog home — paginated post listing."""
    from app.services.blog_service import list_posts, list_all_tags

    page = request.args.get("page", 1, type=int)
    tag = request.args.get("tag", "").strip() or None
    search = request.args.get("q", "").strip() or None

    result = list_posts(
        status="published",
        tag=tag,
        search=search,
        page=page,
        per_page=12,
    )

    total_pages = math.ceil(result["total"] / result["per_page"]) if result["total"] else 1
    all_tags = list_all_tags()

    return render_template(
        "blog/index.html",
        posts=result["posts"],
        page=page,
        total_pages=total_pages,
        total=result["total"],
        current_tag=tag,
        search=search,
        all_tags=all_tags,
        site_name=current_app.config["SITE_NAME"],
    )


@blog_bp.route("/post/<slug>")
def post_detail(slug):
    """Single post page with full content and SEO."""
    from app.services.blog_service import get_post_by_slug, list_post_images
    from app.services.seo_service import generate_post_seo

    post = get_post_by_slug(slug)
    if not post or post.get("status") != "published":
        abort(404)

    images = list_post_images(post["id"])
    seo = generate_post_seo(post)

    # Estimate reading time (~200 words/min)
    word_count = len(post.get("markdown_content", "").split())
    reading_time = max(1, round(word_count / 200))

    return render_template(
        "blog/post.html",
        post=post,
        images=images,
        seo=seo,
        reading_time=reading_time,
        json_ld=json.dumps(seo["json_ld"]),
        site_name=current_app.config["SITE_NAME"],
    )


@blog_bp.route("/tag/<tag>")
def tag_page(tag):
    """Posts filtered by tag."""
    from app.services.blog_service import list_posts, list_all_tags

    page = request.args.get("page", 1, type=int)

    result = list_posts(
        status="published",
        tag=tag,
        page=page,
        per_page=12,
    )

    total_pages = math.ceil(result["total"] / result["per_page"]) if result["total"] else 1
    all_tags = list_all_tags()

    return render_template(
        "blog/index.html",
        posts=result["posts"],
        page=page,
        total_pages=total_pages,
        total=result["total"],
        current_tag=tag,
        search=None,
        all_tags=all_tags,
        site_name=current_app.config["SITE_NAME"],
    )


@blog_bp.route("/sitemap.xml")
def sitemap():
    """XML sitemap (also available at /api/sitemap.xml)."""
    from app.services.seo_service import generate_sitemap_xml

    xml = generate_sitemap_xml()
    return Response(xml, mimetype="application/xml")


@blog_bp.route("/feed.xml")
def rss():
    """RSS feed (also available at /api/feed/rss)."""
    from app.services.seo_service import generate_rss_feed

    rss_xml = generate_rss_feed()
    return Response(rss_xml, mimetype="application/rss+xml")


@blog_bp.route("/robots.txt")
def robots():
    """Robots.txt for search engine crawlers."""
    site_url = current_app.config.get("SITE_URL", "http://localhost:8000")
    robots_txt = f"""User-agent: *
Allow: /
Disallow: /admin/
Disallow: /auth/
Disallow: /api/

Sitemap: {site_url}/sitemap.xml
"""
    return Response(robots_txt, mimetype="text/plain")


# ─── Error Handlers ──────────────────────────────────────


@blog_bp.app_errorhandler(404)
def not_found(e):
    if request.path.startswith("/api/"):
        return {"error": "Not found"}, 404
    return render_template("blog/404.html", site_name=current_app.config["SITE_NAME"]), 404


@blog_bp.app_errorhandler(500)
def server_error(e):
    if request.path.startswith("/api/"):
        return {"error": "Internal server error"}, 500
    return render_template("blog/500.html", site_name=current_app.config["SITE_NAME"]), 500
