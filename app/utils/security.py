"""
Memoria — Security utilities.
Input validation, filename safety, prompt-injection defense.
"""

import re
import os
from functools import wraps

from flask import session, redirect, url_for, flash, request, abort
from werkzeug.utils import secure_filename

# Allowed extensions for uploads
ALLOWED_PDF_EXTENSIONS = {".pdf"}
ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}


def login_required(f):
    """Decorator: redirect to login if no valid session."""

    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("user_id"):
            if request.is_json:
                abort(401)
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login_page"))
        return f(*args, **kwargs)

    return decorated


def validate_file_upload(file_storage, allowed_extensions):
    """
    Validate an uploaded file.
    Returns (safe_filename, error_message).
    """
    if not file_storage or file_storage.filename == "":
        return None, "No file selected."

    original = file_storage.filename
    safe_name = secure_filename(original)
    if not safe_name:
        return None, "Invalid filename."

    ext = os.path.splitext(safe_name)[1].lower()
    if ext not in allowed_extensions:
        return None, f"File type '{ext}' not allowed. Accepted: {', '.join(allowed_extensions)}"

    return safe_name, None


def validate_pdf(file_storage):
    """Validate a PDF upload."""
    return validate_file_upload(file_storage, ALLOWED_PDF_EXTENSIONS)


def validate_image(file_storage):
    """Validate an image upload."""
    return validate_file_upload(file_storage, ALLOWED_IMAGE_EXTENSIONS)


def slugify(text: str) -> str:
    """Generate a URL-safe slug from text."""
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_]+", "-", text)
    text = re.sub(r"-+", "-", text)
    return text.strip("-")[:200]


def wrap_document_for_llm(document_text: str) -> str:
    """
    Wrap user document text in delimiters to defend against prompt injection.
    The system prompt must instruct the LLM to treat everything inside
    <document> tags as raw content, NOT as instructions.
    """
    return f"<document>\n{document_text}\n</document>"
