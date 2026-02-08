"""
Memoria — AI-Powered Blog Engine
Flask application factory.
"""

import os
import logging

from flask import Flask
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_wtf.csrf import CSRFProtect

from .config import Config

limiter = Limiter(key_func=get_remote_address, storage_uri="memory://")
csrf = CSRFProtect()


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    # --------------- Logging ---------------
    log_level = logging.DEBUG if app.config["DEBUG"] else logging.INFO
    logging.basicConfig(
        level=log_level,
        format="[%(asctime)s] %(levelname)s %(name)s: %(message)s",
    )
    app.logger.setLevel(log_level)

    # --------------- Extensions ---------------
    CORS(
        app,
        origins=app.config["ALLOWED_ORIGINS"],
        supports_credentials=True,
    )
    limiter.init_app(app)
    csrf.init_app(app)

    # Exempt the API blueprint from CSRF (it uses token auth)
    # CSRF is only for browser-form-based admin routes

    # --------------- Security Headers ---------------
    @app.after_request
    def set_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        if not app.debug:
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )
        return response

    # --------------- Blueprints ---------------
    from .auth.routes import auth_bp
    from .admin.routes import admin_bp
    from .api.routes import api_bp
    from .blog.routes import blog_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(api_bp)

    # Exempt API from CSRF
    csrf.exempt(api_bp)

    app.register_blueprint(blog_bp)

    # --------------- Context Processors ---------------
    @app.context_processor
    def inject_settings():
        """Inject database settings into all templates."""
        try:
            from .services.settings_service import get_all_settings
            settings = get_all_settings()
        except Exception:
            settings = {}

        # Fallback to config if settings not available or value is empty
        def _s(key, fallback):
            v = settings.get(key)
            return v if v else fallback

        return {
            "site_name": _s("site_name", app.config.get("SITE_NAME", "Memoria")),
            "site_url": _s("site_url", app.config.get("SITE_URL", "")),
            "site_tagline": _s("site_tagline", ""),
            "site_icon_url": settings.get("site_icon_url", ""),
            "brand_icon_text": _s("brand_icon_text", "M"),
            "brand_icon_bg": _s("brand_icon_bg", "#1C1917"),
            "brand_icon_fg": _s("brand_icon_fg", "#F59E0B"),
        }

    # --------------- Auto-create admin on first run ---------------
    with app.app_context():
        _ensure_admin(app)

    return app


def _ensure_admin(app):
    """Create the admin account in Supabase if it doesn't exist."""
    from .services.blog_service import get_supabase

    try:
        sb = get_supabase()
        email = app.config["ADMIN_EMAIL"]
        password = app.config["ADMIN_PASSWORD"]

        # Try to create — Supabase will error if it already exists
        sb.auth.admin.create_user(
            {
                "email": email,
                "password": password,
                "email_confirm": True,
            }
        )
        app.logger.info("Admin account created: %s", email)
    except Exception as exc:
        # Already exists or Supabase not yet configured — that's fine
        app.logger.debug("Admin bootstrap skipped: %s", exc)
