"""
Memoria — HTML sanitization using nh3.
Ensures all user-editable HTML is safe before storage/rendering.
"""

import nh3

# Tags allowed in blog post HTML output
BLOG_TAGS = {
    "p", "br", "b", "i", "strong", "em", "a", "u", "s", "del",
    "ul", "ol", "li",
    "h1", "h2", "h3", "h4", "h5", "h6",
    "blockquote", "code", "pre",
    "img", "figure", "figcaption",
    "table", "thead", "tbody", "tfoot", "tr", "th", "td",
    "hr", "div", "span", "sup", "sub",
}

# Attributes allowed per tag
BLOG_ATTRIBUTES = {
    "a": {"href", "title", "rel", "target"},
    "img": {"src", "alt", "title", "width", "height", "loading"},
    "code": {"class"},  # for syntax-highlighted code blocks
    "pre": {"class"},
    "td": {"align"},
    "th": {"align"},
    "div": {"class"},
    "span": {"class"},
}

ALLOWED_URL_SCHEMES = {"http", "https", "mailto"}


def sanitize_html(html: str) -> str:
    """Sanitize HTML for safe rendering in blog posts."""
    if not html:
        return ""
    return nh3.clean(
        html,
        tags=BLOG_TAGS,
        attributes=BLOG_ATTRIBUTES,
        url_schemes=ALLOWED_URL_SCHEMES,
        link_rel="noopener noreferrer nofollow",
        strip_comments=True,
    )


def escape_text(text: str) -> str:
    """Escape all HTML in a plain text string."""
    if not text:
        return ""
    return nh3.clean_text(text)
