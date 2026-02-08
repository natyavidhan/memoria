# Site Settings Setup

## Database Migration

Run this migration in your Supabase SQL Editor:

```bash
# Navigate to Supabase Dashboard → SQL Editor → New Query
# Copy and paste the contents of migrations/002_site_settings.sql
```

This creates the `site_settings` table with default values.

## Accessing Settings

1. Log in to admin panel at `/auth/login`
2. Go to Dashboard
3. Click "Settings" button in the header
4. Edit any setting and click "Save Settings"

## Available Settings

### Branding
- **Site Name** — Your blog's name (appears in nav, title tags)
- **Site Tagline** — Short description
- **Brand Icon Text** — Single letter/emoji in navigation (default: "M")
- **Brand Icon Background** — Hex color for icon background
- **Brand Icon Foreground** — Hex color for icon text

### Theme Colors
- **Accent Color** — Primary accent color
- **Accent Hover Color** — Hover state color
- **Background Color** — Page background
- **Text Color** — Primary text color

### General
- **Site URL** — Your blog URL (no trailing slash)
- **Footer Text** — Custom footer text
- **Footer Link** — URL for footer link
- **Enable Search** — Show/hide search bar
- **Posts Per Page** — Pagination count

### SEO
- **Site Description** — Default meta description

## How It Works

- Settings are stored in Supabase `site_settings` table
- Values are cached in memory for performance
- Templates receive settings via context processor (`site_name`, `site_url`, `brand_icon_text`, etc.)
- Falls back to `.env` config if database unavailable
- Cache clears automatically when settings are updated

## Customizing Further

To add new settings:

1. Insert into `site_settings` table:
   ```sql
   INSERT INTO site_settings (key, value, value_type, category, label, description)
   VALUES ('my_setting', 'default_value', 'string', 'general', 'My Setting', 'Description here');
   ```

2. Access in templates:
   ```jinja2
   {{ site_name }}
   ```

3. Or in Python code:
   ```python
   from app.services.settings_service import get_setting
   value = get_setting('my_setting', 'default')
   ```
