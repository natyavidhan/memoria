"""
Memoria — Authentication routes.
Single admin account via Supabase Auth.
"""

import logging

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from app import limiter

logger = logging.getLogger(__name__)

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


@auth_bp.route("/login", methods=["GET"])
def login_page():
    """Render the login form."""
    if session.get("user_id"):
        return redirect(url_for("admin.dashboard"))
    return render_template("auth/login.html")


@auth_bp.route("/login", methods=["POST"])
@limiter.limit("10 per minute")
def login():
    """Authenticate admin via Supabase."""
    from app.services.blog_service import get_supabase

    email = request.form.get("email", "").strip()
    password = request.form.get("password", "")

    if not email or not password:
        flash("Email and password are required.", "error")
        return redirect(url_for("auth.login_page"))

    try:
        sb = get_supabase()
        result = sb.auth.sign_in_with_password(
            {"email": email, "password": password}
        )

        user = result.user
        if not user:
            flash("Invalid credentials.", "error")
            return redirect(url_for("auth.login_page"))

        # Verify this is the admin account
        admin_email = current_app.config["ADMIN_EMAIL"]
        if user.email != admin_email:
            flash("Unauthorized account.", "error")
            sb.auth.sign_out()
            return redirect(url_for("auth.login_page"))

        # Set session
        session.permanent = True
        session["user_id"] = user.id
        session["user_email"] = user.email
        session["access_token"] = result.session.access_token

        logger.info("Admin logged in: %s", email)
        return redirect(url_for("admin.dashboard"))

    except Exception as e:
        logger.warning("Login failed for %s: %s", email, e)
        flash("Invalid credentials.", "error")
        return redirect(url_for("auth.login_page"))


@auth_bp.route("/logout", methods=["GET", "POST"])
def logout():
    """Log out and clear session."""
    from app.services.blog_service import get_supabase

    try:
        sb = get_supabase()
        sb.auth.sign_out()
    except Exception:
        pass

    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for("auth.login_page"))
