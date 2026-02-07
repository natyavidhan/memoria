"""
Memoria — Admin routes.
Dashboard, PDF upload, post editor, image management.
"""

import logging
import uuid
from concurrent.futures import ThreadPoolExecutor

from flask import (
    Blueprint,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)

from app.utils.security import login_required, validate_image, validate_pdf

logger = logging.getLogger(__name__)

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

# Background task tracker
_executor = ThreadPoolExecutor(max_workers=2)
_tasks = {}  # task_id -> {"status": str, "message": str, "post_id": str|None}


@admin_bp.route("/")
@login_required
def dashboard():
    """Admin dashboard — list all posts."""
    from app.services.blog_service import list_posts

    page = request.args.get("page", 1, type=int)
    search = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "")

    result = list_posts(
        status=status_filter or None,
        search=search or None,
        page=page,
        per_page=12,
    )

    return render_template(
        "admin/dashboard.html",
        posts=result["posts"],
        total=result["total"],
        page=page,
        per_page=result["per_page"],
        search=search,
        status_filter=status_filter,
    )


@admin_bp.route("/upload", methods=["GET"])
@login_required
def upload_page():
    """Render the PDF upload form."""
    return render_template("admin/upload.html")


@admin_bp.route("/upload", methods=["POST"])
@login_required
def upload_pdf():
    """Handle PDF upload and start background processing."""
    file = request.files.get("pdf")
    safe_name, error = validate_pdf(file)
    if error:
        flash(error, "error")
        return redirect(url_for("admin.upload_page"))

    file_bytes = file.read()
    task_id = str(uuid.uuid4())

    _tasks[task_id] = {
        "status": "processing",
        "message": "Starting PDF extraction...",
        "post_id": None,
    }

    # Get config values inside request context
    app = current_app._get_current_object()

    _executor.submit(_process_pdf_task, app, task_id, file_bytes, safe_name)

    return render_template("admin/processing.html", task_id=task_id)


@admin_bp.route("/status/<task_id>")
@login_required
def task_status(task_id):
    """Poll processing status."""
    task = _tasks.get(task_id)
    if not task:
        return jsonify({"status": "unknown", "message": "Task not found"}), 404
    return jsonify(task)


@admin_bp.route("/edit/<post_id>", methods=["GET"])
@login_required
def editor(post_id):
    """Render the Markdown editor for a post."""
    from app.services.blog_service import get_post, list_post_images

    post = get_post(post_id)
    if not post:
        flash("Post not found.", "error")
        return redirect(url_for("admin.dashboard"))

    images = list_post_images(post_id)

    return render_template("admin/editor.html", post=post, images=images)


@admin_bp.route("/new", methods=["GET"])
@login_required
def new_post():
    """Create a blank new post and redirect to editor."""
    from app.services.blog_service import create_post

    post = create_post(
        title="Untitled Post",
        markdown_content="",
        status="draft",
    )

    return redirect(url_for("admin.editor", post_id=post["id"]))


@admin_bp.route("/delete/<post_id>", methods=["POST"])
@login_required
def delete_post(post_id):
    """Delete a post."""
    from app.services.blog_service import delete_post as svc_delete

    svc_delete(post_id)
    flash("Post deleted.", "info")
    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/upload-image/<post_id>", methods=["POST"])
@login_required
def upload_image(post_id):
    """Upload an additional image for a post."""
    from app.services.blog_service import get_post, create_image_record
    from app.services.image_service import upload_user_image

    post = get_post(post_id)
    if not post:
        return jsonify({"error": "Post not found"}), 404

    file = request.files.get("image")
    safe_name, error = validate_image(file)
    if error:
        return jsonify({"error": error}), 400

    file_bytes = file.read()
    result = upload_user_image(file_bytes, safe_name, post["slug"])

    if not result:
        return jsonify({"error": "Upload failed"}), 500

    # Save image record
    record = create_image_record(
        post_id=post_id,
        storage_path=result.get("storage_path", ""),
        public_url=result["public_url"],
        caption=result.get("caption", ""),
        alt_text=result.get("alt_text", ""),
    )

    return jsonify(
        {
            "success": True,
            "image": record,
            "markdown": f"![{record.get('alt_text', 'image')}]({record['public_url']})",
        }
    )


def _process_pdf_task(app, task_id: str, file_bytes: bytes, filename: str):
    """Background task: Extract PDF → Caption images → Format with AI → Save."""
    with app.app_context():
        try:
            _tasks[task_id]["message"] = "Extracting text and images from PDF..."

            # Step 1: Extract PDF
            from app.services.pdf_processor import extract_pdf

            extraction = extract_pdf(file_bytes)

            _tasks[task_id]["message"] = (
                f"Extracted {len(extraction.nodes)} content blocks and "
                f"{len(extraction.images)} images. Processing images..."
            )

            # Step 2: Upload and caption images
            from app.services.image_service import (
                caption_image,
                upload_image_to_supabase,
            )

            temp_slug = f"draft-{uuid.uuid4().hex[:8]}"
            images_metadata = []

            for idx, img in enumerate(extraction.images):
                _tasks[task_id][
                    "message"
                ] = f"Processing image {idx + 1}/{len(extraction.images)}..."

                # Caption the image
                caption_data = caption_image(img.data, img.ext)

                # Upload to Supabase
                public_url = upload_image_to_supabase(
                    img.data, img.ext, temp_slug, idx
                )

                images_metadata.append(
                    {
                        "public_url": public_url or "",
                        "caption": caption_data["caption"],
                        "alt_text": caption_data["alt_text"],
                        "context": caption_data["context"],
                        "page": img.page,
                        "position": img.position,
                        "storage_path": f"posts/{temp_slug}/img_{idx}.{img.ext}",
                    }
                )

            # Step 3: Format with Groq AI
            _tasks[task_id][
                "message"
            ] = "Formatting document with AI (preserving original text)..."

            from app.services.ai_writer import (
                format_document_to_markdown,
                generate_metadata,
            )

            markdown = format_document_to_markdown(
                extraction.nodes, images_metadata
            )

            # Step 4: Generate metadata
            _tasks[task_id]["message"] = "Generating title and metadata..."
            metadata = generate_metadata(markdown)

            # Step 5: Create the post
            from app.services.blog_service import create_post, create_image_record

            post = create_post(
                title=metadata["title"],
                markdown_content=markdown,
                excerpt=metadata["excerpt"],
                tags=metadata["tags"],
                meta_description=metadata["meta_description"],
                og_image_url=(
                    images_metadata[0]["public_url"] if images_metadata else ""
                ),
                source_pdf_path=filename,
                status="draft",
            )

            # Step 6: Link images to the post
            for img_meta in images_metadata:
                create_image_record(
                    post_id=post["id"],
                    storage_path=img_meta.get("storage_path", ""),
                    public_url=img_meta["public_url"],
                    caption=img_meta.get("caption", ""),
                    alt_text=img_meta.get("alt_text", ""),
                    source_page_number=img_meta.get("page", 0),
                )

            _tasks[task_id] = {
                "status": "complete",
                "message": "Blog post created successfully!",
                "post_id": post["id"],
            }

            logger.info(
                "PDF processing complete: %s → post %s",
                filename,
                post["id"],
            )

        except Exception as e:
            logger.exception("PDF processing failed for task %s", task_id)
            _tasks[task_id] = {
                "status": "error",
                "message": f"Processing failed: {str(e)}",
                "post_id": None,
            }
