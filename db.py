import hashlib
import random
import re
import string
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any
import asyncpg
import config

pool: Optional[asyncpg.Pool] = None


async def init_db() -> asyncpg.Pool:
    global pool
    pool = await asyncpg.create_pool(
        dsn=config.DATABASE_URL,
        min_size=1,
        max_size=10,
        statement_cache_size=0,
    )
    async with pool.acquire() as conn:
        await conn.execute("""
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
            referrals_count INT NOT NULL DEFAULT 0,
            vip_until TIMESTAMPTZ,
            is_lifetime_vip BOOLEAN NOT NULL DEFAULT FALSE,
            vip_filter_country TEXT,
            vip_filter_city TEXT,
            daily_views INT NOT NULL DEFAULT 0,
            daily_views_date DATE DEFAULT CURRENT_DATE,
            last_active_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            reminder_sent BOOLEAN NOT NULL DEFAULT FALSE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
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
            viewed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            UNIQUE(viewer_id, target_id)
        );

        CREATE TABLE IF NOT EXISTS reports (
            id BIGSERIAL PRIMARY KEY,
            reporter_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            reported_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            reason TEXT,
            status TEXT NOT NULL DEFAULT 'pending',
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
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            refund_deadline TIMESTAMPTZ NOT NULL
        );

        ALTER TABLE users
            ADD COLUMN IF NOT EXISTS username TEXT,
            ADD COLUMN IF NOT EXISTS role TEXT NOT NULL DEFAULT 'user',
            ADD COLUMN IF NOT EXISTS lang TEXT NOT NULL DEFAULT 'ru',
            ADD COLUMN IF NOT EXISTS rules_accepted BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS reg_step TEXT NOT NULL DEFAULT 'lang',
            ADD COLUMN IF NOT EXISTS name TEXT,
            ADD COLUMN IF NOT EXISTS age INT,
            ADD COLUMN IF NOT EXISTS gender TEXT,
            ADD COLUMN IF NOT EXISTS target_gender TEXT DEFAULT 'ALL',
            ADD COLUMN IF NOT EXISTS photo_id TEXT,
            ADD COLUMN IF NOT EXISTS media_unique_id TEXT,
            ADD COLUMN IF NOT EXISTS verify_video_id TEXT,
            ADD COLUMN IF NOT EXISTS is_verified BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS verify_pending BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS bio TEXT DEFAULT '',
            ADD COLUMN IF NOT EXISTS interests TEXT DEFAULT '',
            ADD COLUMN IF NOT EXISTS country_code TEXT,
            ADD COLUMN IF NOT EXISTS country TEXT,
            ADD COLUMN IF NOT EXISTS city TEXT,
            ADD COLUMN IF NOT EXISTS geo_lat DOUBLE PRECISION,
            ADD COLUMN IF NOT EXISTS geo_lon DOUBLE PRECISION,
            ADD COLUMN IF NOT EXISTS has_geo BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS is_banned BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS banned_until TIMESTAMPTZ,
            ADD COLUMN IF NOT EXISTS ban_reason TEXT,
            ADD COLUMN IF NOT EXISTS reports_count INT NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS ref_code TEXT,
            ADD COLUMN IF NOT EXISTS referred_by BIGINT,
            ADD COLUMN IF NOT EXISTS referrals_count INT NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS vip_until TIMESTAMPTZ,
            ADD COLUMN IF NOT EXISTS is_lifetime_vip BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS vip_filter_country TEXT,
            ADD COLUMN IF NOT EXISTS vip_filter_city TEXT,
            ADD COLUMN IF NOT EXISTS daily_views INT NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS daily_views_date DATE DEFAULT CURRENT_DATE,
            ADD COLUMN IF NOT EXISTS last_active_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            ADD COLUMN IF NOT EXISTS reminder_sent BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT NOW();

        DO $$
        DECLARE
            r RECORD;
        BEGIN
            FOR r IN
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = 'users'
                  AND is_nullable = 'NO'
                  AND column_name NOT IN (
                      'user_id', 'role', 'lang', 'rules_accepted', 'reg_step',
                      'is_verified', 'verify_pending', 'has_geo', 'is_active',
                      'is_banned', 'reports_count', 'referrals_count',
                      'is_lifetime_vip', 'daily_views', 'last_active_at',
                      'reminder_sent', 'created_at'
                  )
            LOOP
                EXECUTE format('ALTER TABLE users ALTER COLUMN %I DROP NOT NULL', r.column_name);
            END LOOP;
        END $$;

        ALTER TABLE likes_views
            ADD COLUMN IF NOT EXISTS message_text TEXT,
            ADD COLUMN IF NOT EXISTS voice_file_id TEXT,
            ADD COLUMN IF NOT EXISTS video_note_file_id TEXT,
            ADD COLUMN IF NOT EXISTS viewed_at TIMESTAMPTZ NOT NULL DEFAULT NOW();

        ALTER TABLE reports
            ADD COLUMN IF NOT EXISTS reason TEXT,
            ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'pending',
            ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT NOW();

        ALTER TABLE payments
            ADD COLUMN IF NOT EXISTS tariff TEXT,
            ADD COLUMN IF NOT EXISTS days INT NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS amount INT NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'paid',
            ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            ADD COLUMN IF NOT EXISTS refund_deadline TIMESTAMPTZ NOT NULL DEFAULT NOW();

        CREATE UNIQUE INDEX IF NOT EXISTS idx_users_media_unique
            ON users(media_unique_id) WHERE media_unique_id IS NOT NULL;
        CREATE UNIQUE INDEX IF NOT EXISTS idx_users_ref_code
            ON users(ref_code) WHERE ref_code IS NOT NULL;
        CREATE INDEX IF NOT EXISTS idx_users_active_search
            ON users(is_active, is_banned, age, gender, lang, country_code);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_lv_viewer_target
            ON likes_views(viewer_id, target_id);
        CREATE INDEX IF NOT EXISTS idx_lv_target_action
            ON likes_views(target_id, action, viewed_at DESC);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_payments_charge_id
            ON payments(telegram_payment_charge_id);
        """)
    return pool


async def close_db() -> None:
    if pool:
        await pool.close()


def generate_ref_code(length: int = 5) -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(random.choices(alphabet, k=length))


def is_vip_record(user: Optional[asyncpg.Record]) -> bool:
    if not user:
        return False
    if user["is_lifetime_vip"]:
        return True
    vip_until = user["vip_until"]
    if vip_until and vip_until > datetime.now(timezone.utc):
        return True
    return False


def is_user_banned(user: Optional[asyncpg.Record]) -> bool:
    return bool(user and user["is_banned"])


is_user_vip = is_vip_record
is_vip = is_vip_record


def parse_ban_duration(raw: str) -> Optional[timedelta]:
    text = raw.strip().lower()
    if any(w in text for w in ("навсегда", "вечн", "perm", "forever", "0")):
        return None
    m = re.search(r"(\d+)", text)
    if not m:
        return timedelta(days=1)
    val = int(m.group(1))
    if any(w in text for w in ("час", "ч", "hour", "h")):
        return timedelta(hours=max(1, val))
    if any(w in text for w in ("мин", "min", "m")):
        return timedelta(minutes=max(1, val))
    return timedelta(days=max(1, val))


async def get_user(user_id: int) -> Optional[asyncpg.Record]:
    return await pool.fetchrow("SELECT * FROM users WHERE user_id = $1", user_id)


async def sync_username_and_activity(user_id: int, username: Optional[str]) -> Optional[asyncpg.Record]:
    return await pool.fetchrow(
        """
        UPDATE users
        SET username = $2,
            last_active_at = NOW(),
            reminder_sent = FALSE
        WHERE user_id = $1
        RETURNING *
        """,
        user_id, username,
    )


async def find_user_by_query(q: str) -> Optional[asyncpg.Record]:
    clean = q.strip().lstrip("@")
    if clean.isdigit():
        return await pool.fetchrow("SELECT * FROM users WHERE user_id = $1", int(clean))
    return await pool.fetchrow("SELECT * FROM users WHERE LOWER(username) = LOWER($1)", clean)


async def ensure_user(user_id: int, username: Optional[str], ref_code_arg: Optional[str] = None) -> asyncpg.Record:
    user = await get_user(user_id)
    if user:
        return user
    referred_by = None
    if ref_code_arg:
        inviter = await pool.fetchrow("SELECT user_id FROM users WHERE ref_code = $1", ref_code_arg.strip())
        if inviter and inviter["user_id"] != user_id:
            referred_by = inviter["user_id"]

    for _ in range(10):
        code = generate_ref_code(5)
        exists = await pool.fetchval("SELECT 1 FROM users WHERE ref_code = $1", code)
        if not exists:
            break

    role = "admin" if user_id == config.ADMIN_ID else "user"
    return await pool.fetchrow(
        """
        INSERT INTO users (user_id, username, role, ref_code, referred_by)
        VALUES ($1, $2, $3, $4, $5)
        ON CONFLICT (user_id) DO UPDATE SET username = EXCLUDED.username
        RETURNING *
        """,
        user_id, username, role, code, referred_by,
    )


async def update_user(user_id: int, **fields: Any) -> None:
    if not fields:
        return
    keys = list(fields.keys())
    vals = list(fields.values())
    sets = ", ".join(f"{k} = ${i + 2}" for i, k in enumerate(keys))
    await pool.execute(f"UPDATE users SET {sets} WHERE user_id = $1", user_id, *vals)


async def is_media_unique(media_unique_id: str, user_id: int) -> bool:
    row = await pool.fetchrow(
        "SELECT user_id FROM users WHERE media_unique_id = $1 AND user_id != $2",
        media_unique_id, user_id,
    )
    return row is None


async def grant_vip_days(user_id: int, days: int, lifetime: bool = False) -> None:
    if lifetime:
        await pool.execute("UPDATE users SET is_lifetime_vip = TRUE WHERE user_id = $1", user_id)
        return
    await pool.execute(
        """
        UPDATE users
        SET vip_until = GREATEST(COALESCE(vip_until, NOW()), NOW()) + ($2 || ' days')::interval
        WHERE user_id = $1
        """,
        user_id, str(days),
    )


async def process_referral_completion(new_user_id: int) -> Optional[Dict[str, Any]]:
    user = await get_user(new_user_id)
    if not user or not user["referred_by"]:
        return None
    inviter_id = user["referred_by"]
    already = await pool.fetchval(
        "SELECT 1 FROM users WHERE user_id = $1 AND referred_by = -1", new_user_id
    )
    if already:
        return None
    await pool.execute("UPDATE users SET referred_by = -1 WHERE user_id = $1", new_user_id)
    inviter = await pool.fetchrow(
        """
        UPDATE users
        SET referrals_count = referrals_count + 1
        WHERE user_id = $1
        RETURNING user_id, lang, referrals_count
        """,
        inviter_id,
    )
    if inviter and inviter["referrals_count"] % 10 == 0:
        await grant_vip_days(inviter_id, 7)
        return {"inviter_id": inviter_id, "lang": inviter["lang"], "count": inviter["referrals_count"], "days": 7}
    return None


async def get_cached_translation(text: str, target_lang: str) -> Optional[str]:
    h = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return await pool.fetchval(
        "SELECT translated_text FROM translations_cache WHERE source_hash = $1 AND target_lang = $2",
        h, target_lang,
    )


async def save_cached_translation(text: str, target_lang: str, translated: str) -> None:
    h = hashlib.sha256(text.encode("utf-8")).hexdigest()
    await pool.execute(
        """
        INSERT INTO translations_cache (source_hash, target_lang, translated_text)
        VALUES ($1, $2, $3)
        ON CONFLICT (source_hash, target_lang) DO UPDATE SET translated_text = EXCLUDED.translated_text
        """,
        h, target_lang, translated,
    )
