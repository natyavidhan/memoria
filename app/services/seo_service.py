"""
Memoria — SEO Service
Generates meta tags, JSON-LD structured data, sitemaps, and RSS feeds.
"""

import logging
from datetime import datetime, timezone
from xml.etree.ElementTree import Element, SubElement, tostring

from flask import current_app

from .blog_service import list_posts

logger = logging.getLogger(__name__)


def generate_post_seo(post: dict) -> dict:
    """
    Generate SEO metadata for a single post.
    Returns a dict with all SEO fields needed by templates / API.
    Uses database settings with config fallback.
    """
    from .settings_service import get_setting
    
    site_url = get_setting("site_url", current_app.config.get("SITE_URL", ""))
    site_name = get_setting("site_name", current_app.config.get("SITE_NAME", "Memoria"))

    post_url = f"{site_url}/post/{post['slug']}"

    return {
        "title": f"{post['title']} | {site_name}",
        "meta_description": post.get("meta_description", post.get("excerpt", ""))[:160],
        "canonical_url": post_url,
        "keywords": ", ".join(post.get("tags", [])),
        "og": {
            "og:title": post["title"],
            "og:description": post.get("meta_description", post.get("excerpt", ""))[:200],
            "og:url": post_url,
            "og:type": "article",
            "og:image": post.get("og_image_url", ""),
            "og:site_name": site_name,
            "article:published_time": post.get("published_at", post.get("created_at", "")),
            "article:modified_time": post.get("updated_at", post.get("created_at", "")),
            "article:author": site_name,
            "article:section": post.get("tags", [])[0] if post.get("tags") else "General",
        },
        "twitter": {
            "twitter:card": "summary_large_image" if post.get("og_image_url") else "summary",
            "twitter:title": post["title"],
            "twitter:description": post.get("meta_description", post.get("excerpt", ""))[:200],
            "twitter:image": post.get("og_image_url", ""),
            "twitter:site": f"@{site_name}",
        },
        "json_ld": _generate_json_ld(post, post_url, site_name),
    }


def _generate_json_ld(post: dict, post_url: str, site_name: str) -> dict:
    """
    Generate enhanced JSON-LD structured data for AI search engines.
    Includes BlogPosting with strong entity signals for better AI comprehension.
    """
    from .settings_service import get_setting
    
    site_url = get_setting("site_url", current_app.config.get("SITE_URL", ""))
    
    # Base BlogPosting schema
    json_ld = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "headline": post["title"],
        "description": post.get("meta_description", post.get("excerpt", "")),
        "url": post_url,
        "datePublished": post.get("published_at", post.get("created_at", "")),
        "dateModified": post.get("updated_at", post.get("created_at", "")),
        "image": {
            "@type": "ImageObject",
            "url": post.get("og_image_url", ""),
            "width": 1200,
            "height": 630
        } if post.get("og_image_url") else None,
        "author": {
            "@type": "Organization",
            "name": site_name,
            "url": site_url,
        },
        "publisher": {
            "@type": "Organization",
            "name": site_name,
            "url": site_url,
            "logo": {
                "@type": "ImageObject",
                "url": f"{site_url}/static/img/favicon.svg",
                "width": 60,
                "height": 60
            }
        },
        "keywords": ", ".join(post.get("tags", [])),
        "mainEntityOfPage": {
            "@type": "WebPage",
            "@id": post_url,
        },
        "articleSection": post.get("tags", [])[0] if post.get("tags") else "General",
        "wordCount": len(post.get("markdown_content", "").split()) if post.get("markdown_content") else None,
        "inLanguage": "en-US",
    }
    
    # Remove None values for cleaner output
    json_ld = {k: v for k, v in json_ld.items() if v is not None}
    
    return json_ld


def generate_sitemap_xml() -> str:
    """Generate an XML sitemap for all published posts."""
    from .settings_service import get_setting
    
    site_url = get_setting("site_url", current_app.config.get("SITE_URL", ""))

    urlset = Element("urlset")
    urlset.set("xmlns", "http://www.sitemaps.org/schemas/sitemap/0.9")

    # Homepage
    url_el = SubElement(urlset, "url")
    SubElement(url_el, "loc").text = site_url
    SubElement(url_el, "changefreq").text = "daily"
    SubElement(url_el, "priority").text = "1.0"

    # All published posts
    result = list_posts(status="published", per_page=1000)
    for post in result["posts"]:
        url_el = SubElement(urlset, "url")
        SubElement(url_el, "loc").text = f"{site_url}/post/{post['slug']}"
        if post.get("updated_at"):
            SubElement(url_el, "lastmod").text = post["updated_at"][:10]
        SubElement(url_el, "changefreq").text = "weekly"
        SubElement(url_el, "priority").text = "0.8"

    return '<?xml version="1.0" encoding="UTF-8"?>\n' + tostring(
        urlset, encoding="unicode"
    )


def generate_rss_feed() -> str:
    """Generate an RSS 2.0 feed for published posts."""
    from feedgen.feed import FeedGenerator
    from .settings_service import get_setting

    site_url = get_setting("site_url", current_app.config.get("SITE_URL", ""))
    site_name = get_setting("site_name", current_app.config.get("SITE_NAME", "Memoria"))
    site_description = get_setting("site_description", f"Latest posts from {site_name}")

    fg = FeedGenerator()
    fg.title(site_name)
    fg.link(href=site_url, rel="alternate")
    fg.description(site_description)
    fg.language("en")

    result = list_posts(status="published", per_page=20)
    for post in result["posts"]:
        fe = fg.add_entry()
        fe.id(f"{site_url}/post/{post['slug']}")
        fe.title(post["title"])
        fe.link(href=f"{site_url}/post/{post['slug']}")
        fe.description(post.get("excerpt", ""))

        if post.get("published_at"):
            try:
                pub_date = datetime.fromisoformat(
                    post["published_at"].replace("Z", "+00:00")
                )
                fe.published(pub_date)
            except (ValueError, TypeError):
                pass

        for tag in post.get("tags", []):
            fe.category(term=tag)

    return fg.rss_str(pretty=True).decode("utf-8")
