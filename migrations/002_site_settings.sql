-- ============================================
-- Memoria — Site Settings Table
-- Stores editable site-wide configuration.
-- ============================================

-- ─── Site Settings Table ────────────────────────────────
CREATE TABLE IF NOT EXISTS site_settings (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    key             TEXT UNIQUE NOT NULL,
    value           TEXT DEFAULT '',
    value_type      TEXT NOT NULL DEFAULT 'string' CHECK (value_type IN ('string', 'text', 'json', 'boolean', 'integer')),
    category        TEXT NOT NULL DEFAULT 'general' CHECK (category IN ('general', 'branding', 'theme', 'seo', 'advanced')),
    label           TEXT NOT NULL DEFAULT '',
    description     TEXT DEFAULT '',
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_settings_key ON site_settings (key);
CREATE INDEX IF NOT EXISTS idx_settings_category ON site_settings (category);

-- ─── Default Settings ───────────────────────────────────
INSERT INTO site_settings (key, value, value_type, category, label, description) VALUES
    ('site_name', 'Memoria', 'string', 'branding', 'Site Name', 'The name of your blog'),
    ('site_tagline', 'AI-powered academic blog engine', 'string', 'branding', 'Site Tagline', 'A short description of your blog'),
    ('site_url', 'http://localhost:8000', 'string', 'general', 'Site URL', 'Your blog URL (no trailing slash)'),
    ('site_description', 'Clear, structured, and authoritative content on various topics', 'text', 'seo', 'Site Description', 'Default meta description for your blog'),
    
    ('site_icon_url', '', 'string', 'branding', 'Site Icon', 'Upload an image for nav icon & favicon (leave blank to use text fallback)'),
    ('brand_icon_text', 'M', 'string', 'branding', 'Brand Icon Text', 'Fallback letter shown when no icon image is uploaded'),
    ('brand_icon_bg', '#1C1917', 'string', 'branding', 'Brand Icon Background', 'Hex color for fallback brand mark background'),
    ('brand_icon_fg', '#F59E0B', 'string', 'branding', 'Brand Icon Foreground', 'Hex color for fallback brand mark text'),
    
    ('theme_accent', '#B45309', 'string', 'theme', 'Accent Color', 'Primary accent color (hex)'),
    ('theme_accent_hover', '#92400E', 'string', 'theme', 'Accent Hover Color', 'Accent color on hover (hex)'),
    ('theme_bg', '#FAF9F7', 'string', 'theme', 'Background Color', 'Page background color (hex)'),
    ('theme_text', '#1C1917', 'string', 'theme', 'Text Color', 'Primary text color (hex)'),
    
    ('footer_text', 'Built with Memoria', 'string', 'general', 'Footer Text', 'Text shown in site footer'),
    ('footer_link', 'https://github.com/natyavidhan/memoria', 'string', 'general', 'Footer Link', 'URL for footer link'),
    
    ('enable_search', 'true', 'boolean', 'general', 'Enable Search', 'Show search bar on blog index'),
    ('posts_per_page', '12', 'integer', 'general', 'Posts Per Page', 'Number of posts to show per page')
ON CONFLICT (key) DO NOTHING;

-- ─── Row Level Security ─────────────────────────────────
ALTER TABLE site_settings ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Public can read settings"
    ON site_settings FOR SELECT
    USING (true);

CREATE POLICY "Service role full access on settings"
    ON site_settings FOR ALL
    USING (auth.role() = 'service_role')
    WITH CHECK (auth.role() = 'service_role');
