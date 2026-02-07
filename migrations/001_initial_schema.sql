-- ============================================
-- Memoria — Initial Database Schema
-- Run this in the Supabase SQL Editor.
-- ============================================

-- Enable UUID generation
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ─── Posts Table ────────────────────────────────────────
CREATE TABLE IF NOT EXISTS posts (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    title           TEXT NOT NULL DEFAULT 'Untitled Post',
    slug            TEXT UNIQUE NOT NULL,
    markdown_content TEXT NOT NULL DEFAULT '',
    html_content    TEXT NOT NULL DEFAULT '',
    excerpt         TEXT DEFAULT '',
    status          TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'published')),
    tags            TEXT[] DEFAULT '{}',
    meta_description TEXT DEFAULT '',
    og_image_url    TEXT DEFAULT '',
    source_pdf_path TEXT DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    published_at    TIMESTAMPTZ
);

-- Indexes for common queries
CREATE INDEX IF NOT EXISTS idx_posts_slug ON posts (slug);
CREATE INDEX IF NOT EXISTS idx_posts_status ON posts (status);
CREATE INDEX IF NOT EXISTS idx_posts_created ON posts (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_posts_tags ON posts USING GIN (tags);

-- Full-text search index
ALTER TABLE posts ADD COLUMN IF NOT EXISTS fts TSVECTOR
    GENERATED ALWAYS AS (
        to_tsvector('english', coalesce(title, '') || ' ' || coalesce(excerpt, '') || ' ' || coalesce(markdown_content, ''))
    ) STORED;
CREATE INDEX IF NOT EXISTS idx_posts_fts ON posts USING GIN (fts);


-- ─── Images Table ───────────────────────────────────────
CREATE TABLE IF NOT EXISTS images (
    id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    post_id             UUID NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    storage_path        TEXT NOT NULL DEFAULT '',
    public_url          TEXT NOT NULL DEFAULT '',
    caption             TEXT DEFAULT '',
    alt_text            TEXT DEFAULT '',
    source_page_number  INTEGER DEFAULT 0,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_images_post ON images (post_id);


-- ─── Row Level Security ─────────────────────────────────

-- Posts: anyone can read published, only service role can write
ALTER TABLE posts ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Public can read published posts"
    ON posts FOR SELECT
    USING (status = 'published');

CREATE POLICY "Service role full access on posts"
    ON posts FOR ALL
    USING (auth.role() = 'service_role')
    WITH CHECK (auth.role() = 'service_role');

-- Images: anyone can read, only service role can write
ALTER TABLE images ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Public can read images"
    ON images FOR SELECT
    USING (true);

CREATE POLICY "Service role full access on images"
    ON images FOR ALL
    USING (auth.role() = 'service_role')
    WITH CHECK (auth.role() = 'service_role');


-- ─── Storage Buckets (run via Supabase Dashboard or API) ─
-- These are comments for reference; create buckets manually or via the client:
--
-- 1. Bucket: "blog-images" (Public)
--    - Allowed MIME types: image/png, image/jpeg, image/gif, image/webp, image/svg+xml
--    - Max file size: 5MB
--
-- 2. Bucket: "pdfs" (Private)
--    - Allowed MIME types: application/pdf
--    - Max file size: 16MB
