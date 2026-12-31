CREATE TABLE IF NOT EXISTS users (
    user_id BIGINT PRIMARY KEY,
    username TEXT,
    role TEXT NOT NULL DEFAULT 'user',
    lang TEXT NOT NULL DEFAULT 'ru',
    rules_accepted BOOLEAN NOT NULL DEFAULT FALSE,
    reg_step TEXT NOT NULL DEFAULT 'lang',
    name TEXT,
    age INT,
    gender TEXT,
    target_gender TEXT DEFAULT 'ALL',
    photo_id TEXT,
    media_unique_id TEXT,
    verify_video_id TEXT,
    is_verified BOOLEAN NOT NULL DEFAULT FALSE,
    verify_pending BOOLEAN NOT NULL DEFAULT FALSE,
    verify_status TEXT NOT NULL DEFAULT 'none',
    bio TEXT DEFAULT '',
    interests TEXT DEFAULT '',
    country_code TEXT,
    country TEXT,
    city TEXT,
    geo_lat DOUBLE PRECISION,
    geo_lon DOUBLE PRECISION,
    has_geo BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT FALSE,
    is_banned BOOLEAN NOT NULL DEFAULT FALSE,
    banned_until TIMESTAMPTZ,
    ban_reason TEXT,
    reports_count INT NOT NULL DEFAULT 0,
    ref_code TEXT UNIQUE,
    referred_by BIGINT,
    referral_counted BOOLEAN NOT NULL DEFAULT FALSE,
    referrals_count INT NOT NULL DEFAULT 0,
    referral_rewards_given INT NOT NULL DEFAULT 0,
    vip_until TIMESTAMPTZ,
    is_lifetime_vip BOOLEAN NOT NULL DEFAULT FALSE,
    vip_expiry_notified_at TIMESTAMPTZ,
    vip_filter_country TEXT,
    vip_filter_city TEXT,
    daily_views INT NOT NULL DEFAULT 0,
    daily_views_date DATE DEFAULT CURRENT_DATE,
    last_active_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    reminder_sent BOOLEAN NOT NULL DEFAULT FALSE,
    last_nudge_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS verification_requests (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    video_note_file_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'pending', 'approved', 'rejected', 'superseded')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    submitted_at TIMESTAMPTZ,
    reviewed_by BIGINT,
    reviewed_at TIMESTAMPTZ,
    review_note TEXT,
    staff_notified_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS translations_cache (
    source_hash TEXT NOT NULL,
    target_lang TEXT NOT NULL,
    translated_text TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (source_hash, target_lang)
);

CREATE TABLE IF NOT EXISTS likes_views (
    id BIGSERIAL PRIMARY KEY,
    viewer_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    target_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    action TEXT NOT NULL,
    message_text TEXT,
    voice_file_id TEXT,
    video_note_file_id TEXT,
    audio_file_id TEXT,
    is_seen_by_target BOOLEAN NOT NULL DEFAULT FALSE,
    viewed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(viewer_id, target_id)
);

CREATE TABLE IF NOT EXISTS reports (
    id BIGSERIAL PRIMARY KEY,
    reporter_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    reported_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    reason TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    staff_notified_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(reporter_id, reported_id)
);

CREATE TABLE IF NOT EXISTS payments (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    telegram_payment_charge_id TEXT UNIQUE NOT NULL,
    tariff TEXT NOT NULL,
    days INT NOT NULL,
    amount INT NOT NULL,
    status TEXT NOT NULL DEFAULT 'paid',
    staff_notified_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    refund_deadline TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_users_active_search
    ON users(is_active, is_banned, age, gender, lang, country_code);
CREATE UNIQUE INDEX IF NOT EXISTS idx_ver_req_active_pending
    ON verification_requests(user_id) WHERE status = 'pending';
CREATE INDEX IF NOT EXISTS idx_ver_req_queue
    ON verification_requests(status, submitted_at ASC, id ASC);
CREATE INDEX IF NOT EXISTS idx_lv_target_action
    ON likes_views(target_id, action, viewed_at DESC);
CREATE INDEX IF NOT EXISTS idx_payments_user
    ON payments(user_id, status, created_at DESC);
