"""
Memoria — Image Service
Handles Moondream captioning and Supabase Storage uploads.
Supports three modes:
  1. Local model — loads vikhyatk/moondream2 directly via transformers (GPU/CPU)
  2. Cloud SDK  — uses the moondream Python package with an API key
  3. Disabled   — gracefully returns placeholder values
"""

import io
import logging
import uuid
from typing import Optional

import torch
from flask import current_app
from PIL import Image

logger = logging.getLogger(__name__)

# Lazy-initialized model reference (either HF model or cloud SDK client)
_model = None
_model_mode = None  # "local" or "cloud"


def _get_device() -> str:
    """Pick the best available device."""
    if torch.cuda.is_available():
        return "cuda"
    if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def _get_moondream():
    """Get or initialize the Moondream model.

    Prefers loading the model directly via transformers for local inference.
    Falls back to the cloud SDK if MOONDREAM_API_KEY is set.
    """
    global _model, _model_mode
    if _model is not None:
        return _model

    api_key = current_app.config.get("MOONDREAM_API_KEY", "")

    # ── Cloud mode (moondream SDK) ──────────────────────────────────────
    if api_key:
        try:
            import moondream as md

            _model = md.vl(api_key=api_key)
            _model_mode = "cloud"
            logger.info("Moondream initialized (cloud mode)")
            return _model
        except Exception as e:
            logger.warning("Moondream cloud init failed: %s", e)
            return None

    # ── Local mode (transformers) ───────────────────────────────────────
    try:
        from transformers import AutoModelForCausalLM

        model_id = current_app.config.get(
            "MOONDREAM_MODEL", "vikhyatk/moondream2"
        )
        revision = current_app.config.get("MOONDREAM_REVISION", "2025-06-21")
        device = _get_device()

        logger.info(
            "Loading Moondream locally: %s (rev %s) on %s",
            model_id, revision, device,
        )
        _model = AutoModelForCausalLM.from_pretrained(
            model_id,
            revision=revision,
            trust_remote_code=True,
            device_map={"": device},
        )
        _model_mode = "local"
        logger.info("Moondream loaded successfully (local, %s)", device)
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

        if _model_mode == "cloud":
            # Cloud SDK: encode then caption/query
            encoded = model.encode_image(img)
            caption_result = model.caption(encoded, length="long")
            caption = caption_result.get("caption", "")

            context_result = model.query(
                encoded,
                "What section of a report or blog post would this image "
                "belong to? What is the main subject? Reply in one short "
                "sentence.",
            )
            context = context_result.get("answer", "")
        else:
            # Local model: pass PIL image directly
            caption_result = model.caption(img, length="long")
            caption = caption_result.get("caption", "")

            context_result = model.query(
                img,
                "What section of a report or blog post would this image "
                "belong to? What is the main subject? Reply in one short "
                "sentence.",
            )
            context = context_result.get("answer", "")

        result["caption"] = caption
        result["alt_text"] = caption[:200] if caption else "Image from document"
        result["context"] = context

    except Exception as e:
        logger.warning("Moondream captioning failed: %s", e)

    return result


def upload_image_to_supabase(
    image_bytes: bytes,
    ext: str,
    slug: str,
    index: int,
) -> tuple[Optional[str], Optional[str]]:
    """
    Upload an image to Supabase Storage.
    Returns (public_url, storage_path), or (None, None) on failure.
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
        return public_url, path

    except Exception as e:
        logger.error("Image upload to Supabase failed: %s", e)
        return None, None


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
    public_url, storage_path = upload_image_to_supabase(
        file_bytes, ext, slug, idx
    )

    if not public_url:
        return None

    return {
        "public_url": public_url,
        "caption": caption_data["caption"],
        "alt_text": caption_data["alt_text"],
        "context": caption_data["context"],
        "storage_path": storage_path,
    }
