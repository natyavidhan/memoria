"""
Memoria — Application configuration loaded from environment variables.
"""

import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    # --- Flask Core ---
    SECRET_KEY = os.environ.get("SECRET_KEY", "change-me")
    DEBUG = os.environ.get("FLASK_DEBUG", "0") == "1"

    # --- Session Security ---
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = 3600  # 1 hour

    # --- Upload Limits ---
    MAX_CONTENT_LENGTH = int(os.environ.get("MAX_UPLOAD_SIZE_MB", 16)) * 1024 * 1024

    # --- Supabase ---
    SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
    SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")

    # --- Groq ---
    GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
    GROQ_MODEL = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")

    # --- Moondream ---
    MOONDREAM_API_KEY = os.environ.get("MOONDREAM_API_KEY", "")
    MOONDREAM_MODEL = os.environ.get("MOONDREAM_MODEL", "vikhyatk/moondream2")
    MOONDREAM_REVISION = os.environ.get("MOONDREAM_REVISION", "2025-06-21")

    # --- Admin ---
    ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@memoria.local")
    ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")

    # --- CORS ---
    ALLOWED_ORIGINS = os.environ.get("ALLOWED_ORIGINS", "*").split(",")

    # --- Site ---
    SITE_NAME = os.environ.get("SITE_NAME", "Memoria")
    SITE_URL = os.environ.get("SITE_URL", "http://localhost:8000").rstrip("/")
