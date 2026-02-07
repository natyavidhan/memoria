"""
Memoria — Image Service
Handles Moondream captioning and Supabase Storage uploads.
Moondream is configurable: local (Moondream Station) or cloud.
"""

import io
import logging
import uuid
from typing import Optional

from flask import current_app
from PIL import Image

logger = logging.getLogger(__name__)

# Lazy-initialized moondream model reference
_model = None


def _get_moondream():
    """Get or initialize the Moondream client."""
    global _model
    if _model is not None:
        return _model

    try:
        import moondream as md

        endpoint = current_app.config.get("MOONDREAM_ENDPOINT", "")
        api_key = current_app.config.get("MOONDREAM_API_KEY", "")

        if api_key:
            # Cloud mode
            _model = md.vl(api_key=api_key)
            logger.info("Moondream initialized (cloud mode)")
        elif endpoint:
            # Local mode (Moondream Station)
            _model = md.vl(endpoint=endpoint)
            logger.info("Moondream initialized (local: %s)", endpoint)
        else:
            logger.warning("No Moondream endpoint or API key configured")
            return None

        return _model
    except Exception as e:
        logger.warning("Moondream unavailable: %s", e)
        return None


def caption_image(image_bytes: bytes, ext: str = "png") -> dict:
    """
    Generate a caption and context description for an image.
    Returns {"caption": str, "context": str, "alt_text": str}
    Gracefully degrades if Moondream is unavailable.
    """
    result = {
        "caption": "",
        "context": "",
        "alt_text": "Image from document",
    }

    model = _get_moondream()
    if not model:
        return result

    try:
        # Convert bytes to PIL Image
        img = Image.open(io.BytesIO(image_bytes))
        if img.mode != "RGB":
            img = img.convert("RGB")

        # Encode once, use for multiple queries
        encoded = model.encode_image(img)

        # Get descriptive caption
        caption_result = model.caption(encoded, length="long")
        caption = caption_result.get("caption", "")
        result["caption"] = caption
        result["alt_text"] = caption[:200] if caption else "Image from document"

        # Get contextual placement hint
        context_result = model.query(
            encoded,
            "What section of a report or blog post would this image belong to? "
            "What is the main subject? Reply in one short sentence.",
        )
        result["context"] = context_result.get("answer", "")

    except Exception as e:
        logger.warning("Moondream captioning failed: %s", e)

    return result


def upload_image_to_supabase(
    image_bytes: bytes,
    ext: str,
    slug: str,
    index: int,
) -> Optional[str]:
    """
    Upload an image to Supabase Storage.
    Returns the public URL, or None on failure.
    """
    from .blog_service import get_supabase

    try:
        sb = get_supabase()
        bucket = "blog-images"

        # Generate a unique filename
        unique_id = uuid.uuid4().hex[:8]
        path = f"posts/{slug}/{unique_id}_img_{index}.{ext}"

        # Determine content type
        content_types = {
            "png": "image/png",
            "jpeg": "image/jpeg",
            "jpg": "image/jpeg",
            "gif": "image/gif",
            "webp": "image/webp",
        }
        content_type = content_types.get(ext.lower(), "image/png")

        # Upload
        sb.storage.from_(bucket).upload(
            path=path,
            file=image_bytes,
            file_options={"content-type": content_type},
        )

        # Get public URL
        public_url = sb.storage.from_(bucket).get_public_url(path)
        logger.info("Image uploaded: %s", public_url)
        return public_url

    except Exception as e:
        logger.error("Image upload to Supabase failed: %s", e)
        return None


def upload_user_image(file_bytes: bytes, filename: str, slug: str) -> Optional[dict]:
    """
    Upload a user-provided image, caption it, and return metadata.
    Used for additional images uploaded via the admin editor.
    """
    import os

    ext = os.path.splitext(filename)[1].lstrip(".").lower() or "png"

    # Caption the image
    caption_data = caption_image(file_bytes, ext)

    # Upload to Supabase
    idx = uuid.uuid4().hex[:6]
    public_url = upload_image_to_supabase(
        file_bytes, ext, slug, idx
    )

    if not public_url:
        return None

    return {
        "public_url": public_url,
        "caption": caption_data["caption"],
        "alt_text": caption_data["alt_text"],
        "context": caption_data["context"],
        "storage_path": f"posts/{slug}/{idx}_img_{idx}.{ext}",
    }
