"""
Memoria — Settings Service
Manages site-wide configuration stored in Supabase.
"""

import logging
from functools import lru_cache
from typing import Any, Optional

from flask import current_app

logger = logging.getLogger(__name__)


def _get_supabase():
    """Get Supabase client (reuses blog_service pattern)."""
    from .blog_service import get_supabase
    return get_supabase()


@lru_cache(maxsize=128)
def get_setting(key: str, default: Any = None) -> Any:
    """
    Get a single setting value by key.
    Returns the default if not found or on error.
    Uses LRU cache for performance (cleared on updates).
    """
    try:
        supabase = _get_supabase()
        result = supabase.table("site_settings").select("value, value_type").eq("key", key).single().execute()
        
        if result.data:
            value = result.data.get("value", default)
            value_type = result.data.get("value_type", "string")
            
            # Type conversion
            if value_type == "boolean":
                return value.lower() in ("true", "1", "yes")
            elif value_type == "integer":
                return int(value)
            elif value_type == "json":
                import json
                return json.loads(value)
            return value
        return default
    except Exception as e:
        logger.warning(f"Failed to get setting '{key}': {e}")
        return default


def get_all_settings(category: Optional[str] = None) -> dict:
    """
    Get all settings, optionally filtered by category.
    Returns a dict of {key: value} with type conversions applied.
    """
    try:
        supabase = _get_supabase()
        query = supabase.table("site_settings").select("*")
        
        if category:
            query = query.eq("category", category)
        
        result = query.execute()
        
        settings = {}
        for row in result.data:
            key = row["key"]
            value = row["value"]
            value_type = row.get("value_type", "string")
            
            # Type conversion
            if value_type == "boolean":
                settings[key] = value.lower() in ("true", "1", "yes")
            elif value_type == "integer":
                settings[key] = int(value) if value else 0
            elif value_type == "json":
                import json
                settings[key] = json.loads(value) if value else {}
            else:
                settings[key] = value
        
        return settings
    except Exception as e:
        logger.error(f"Failed to get all settings: {e}")
        return {}


def get_settings_with_metadata(category: Optional[str] = None) -> list:
    """
    Get all settings with full metadata (label, description, etc).
    Used for admin settings UI.
    """
    try:
        supabase = _get_supabase()
        query = supabase.table("site_settings").select("*").order("category", desc=False)
        
        if category:
            query = query.eq("category", category)
        
        result = query.execute()
        return result.data
    except Exception as e:
        logger.error(f"Failed to get settings metadata: {e}")
        return []


def update_setting(key: str, value: Any) -> bool:
    """
    Update a single setting value.
    Clears the cache for that key.
    """
    try:
        supabase = _get_supabase()
        
        # Convert value to string for storage
        if isinstance(value, bool):
            value_str = "true" if value else "false"
        elif isinstance(value, (dict, list)):
            import json
            value_str = json.dumps(value)
        else:
            value_str = str(value)
        
        from datetime import datetime, timezone
        result = supabase.table("site_settings").update({
            "value": value_str,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }).eq("key", key).execute()
        
        # Clear cache for this key
        get_setting.cache_clear()
        
        logger.info(f"Setting '{key}' updated to '{value_str}' (rows: {len(result.data)})")
        return bool(result.data)
    except Exception as e:
        logger.error(f"Failed to update setting '{key}': {e}")
        return False


def update_multiple_settings(settings: dict) -> bool:
    """
    Update multiple settings at once.
    Input: {key: value, key2: value2, ...}
    """
    try:
        for key, value in settings.items():
            if not update_setting(key, value):
                return False
        return True
    except Exception as e:
        logger.error(f"Failed to update multiple settings: {e}")
        return False


def get_theme_css_vars() -> dict:
    """
    Get theme colors as CSS custom properties.
    Returns dict ready for CSS injection.
    """
    theme_settings = get_all_settings(category="theme")
    branding = get_all_settings(category="branding")
    
    return {
        "accent": theme_settings.get("theme_accent", "#B45309"),
        "accent_hover": theme_settings.get("theme_accent_hover", "#92400E"),
        "bg": theme_settings.get("theme_bg", "#FAF9F7"),
        "text": theme_settings.get("theme_text", "#1C1917"),
        "brand_icon_bg": branding.get("brand_icon_bg", "#1C1917"),
        "brand_icon_fg": branding.get("brand_icon_fg", "#F59E0B"),
    }
