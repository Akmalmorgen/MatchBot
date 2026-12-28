CREATE TABLE IF NOT EXISTS users (
    user_id BIGINT PRIMARY KEY,
    username VARCHAR(64),
    role VARCHAR(16) NOT NULL DEFAULT 'user', -- 'user', 'moderator', 'admin'
    lang VARCHAR(4) NOT NULL DEFAULT 'ru',    -- 'ru', 'uz', 'kz', 'kg', 'tm', 'az'
    reg_step VARCHAR(32) NOT NULL DEFAULT 'lang_rules',
    rules_accepted BOOLEAN NOT NULL DEFAULT FALSE,
    name VARCHAR(64),
    age SMALLINT,
    gender VARCHAR(8),                        -- 'male', 'female'
    target_gender VARCHAR(8),                 -- 'male', 'female', 'all'
    bio TEXT DEFAULT '',
    interests TEXT DEFAULT '',
    photo_file_id TEXT,
    photo_unique_id VARCHAR(128) UNIQUE,
    verify_video_file_id TEXT,
    verify_status VARCHAR(16) NOT NULL DEFAULT 'none', -- 'none', 'pending', 'approved', 'rejected'
    is_verified BOOLEAN NOT NULL DEFAULT FALSE,
    has_geo BOOLEAN NOT NULL DEFAULT FALSE,
    latitude DOUBLE PRECISION,
    longitude DOUBLE PRECISION,
    country_code VARCHAR(4),                  -- 'RU', 'UZ', 'KZ', 'KG', 'TM', 'AZ'
    city VARCHAR(128),
    search_country VARCHAR(8) NOT NULL DEFAULT 'auto', -- 'auto', 'ALL', 'RU', 'UZ', 'KZ', 'KG', 'TM', 'AZ'
    is_active BOOLEAN NOT NULL DEFAULT FALSE,
    is_paused BOOLEAN NOT NULL DEFAULT FALSE,
    vip_until TIMESTAMPTZ,
    is_lifetime_vip BOOLEAN NOT NULL DEFAULT FALSE,
    ref_code VARCHAR(8) UNIQUE,
    referred_by BIGINT REFERENCES users(user_id) ON DELETE SET NULL,
    ref_count_valid INTEGER NOT NULL DEFAULT 0,
    ref_reward_step INTEGER NOT NULL DEFAULT 0,
    daily_views_used INTEGER NOT NULL DEFAULT 0,
    daily_views_date DATE NOT NULL DEFAULT CURRENT_DATE,
    last_active_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    reminder_sent BOOLEAN NOT NULL DEFAULT FALSE,
    banned_until TIMESTAMPTZ,
    is_perm_banned BOOLEAN NOT NULL DEFAULT FALSE,
    ban_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS translations_cache (
    source_text_hash VARCHAR(64) NOT NULL,
    target_lang VARCHAR(4) NOT NULL,
    translated_text TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (source_text_hash, target_lang)
);

CREATE TABLE IF NOT EXISTS payments (
    id SERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    telegram_payment_charge_id VARCHAR(255) UNIQUE NOT NULL,
    tariff VARCHAR(32) NOT NULL,
    amount INTEGER NOT NULL,
    days_granted INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    refund_deadline TIMESTAMPTZ NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'paid' -- 'paid', 'pending_refund', 'refunded'
);

CREATE TABLE IF NOT EXISTS likes_views (
    id BIGSERIAL PRIMARY KEY,
    viewer_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    target_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    action VARCHAR(16) NOT NULL,              -- 'view', 'skip', 'like', 'superlike', 'match'
    message_text TEXT,
    media_type VARCHAR(16),                   -- 'voice', 'video_note'
    media_file_id TEXT,
    is_seen_by_target BOOLEAN NOT NULL DEFAULT FALSE,
    viewed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (viewer_id, target_id)
);

CREATE TABLE IF NOT EXISTS reports (
    id SERIAL PRIMARY KEY,
    reporter_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    target_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    reason TEXT NOT NULL,
    status VARCHAR(16) NOT NULL DEFAULT 'pending', -- 'pending', 'resolved', 'dismissed'
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (reporter_id, target_id)
);

CREATE INDEX IF NOT EXISTS idx_users_feed ON users (is_active, is_paused, is_perm_banned, reg_step, gender, age, country_code, lang);
CREATE INDEX IF NOT EXISTS idx_users_verify ON users (verify_status, created_at);
CREATE INDEX IF NOT EXISTS idx_users_active ON users (last_active_at, reminder_sent);
CREATE INDEX IF NOT EXISTS idx_users_ref ON users (referred_by, ref_count_valid);
CREATE INDEX IF NOT EXISTS idx_likes_target ON likes_views (target_id, action, is_seen_by_target);
CREATE INDEX IF NOT EXISTS idx_likes_viewer ON likes_views (viewer_id, viewed_at);
CREATE INDEX IF NOT EXISTS idx_reports_status ON reports (status, target_id, created_at);
CREATE INDEX IF NOT EXISTS idx_payments_user ON payments (user_id, status, created_at);
