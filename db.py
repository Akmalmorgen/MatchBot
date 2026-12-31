import hashlib
import logging
import random
import re
import string
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional
import asyncpg
import config

logger = logging.getLogger(__name__)
pool: Optional[asyncpg.Pool] = None

ALLOWED_USER_FIELDS = frozenset({
    "username",
    "role",
    "lang",
    "rules_accepted",
    "reg_step",
    "name",
    "age",
    "gender",
    "target_gender",
    "photo_id",
    "media_unique_id",
    "verify_video_id",
    "is_verified",
    "verify_pending",
    "verify_status",
    "bio",
    "interests",
    "country_code",
    "country",
    "city",
    "geo_lat",
    "geo_lon",
    "has_geo",
    "is_active",
    "is_banned",
    "banned_until",
    "ban_reason",
    "reports_count",
    "ref_code",
    "referred_by",
    "referral_counted",
    "referrals_count",
    "referral_rewards_given",
    "vip_until",
    "is_lifetime_vip",
    "vip_expiry_notified_at",
    "vip_filter_country",
    "vip_filter_city",
    "daily_views",
    "daily_views_date",
    "last_active_at",
    "reminder_sent",
    "last_nudge_at",
})

ALLOWED_PAYMENT_STATUSES = frozenset({
    "paid",
    "pending_refund",
    "refund_requested",
    "refund_processing",
    "refunded",
    "rejected_refund",
})


def rec_get(record: Any, key: str, default: Any = None) -> Any:
    """Safe field getter for both asyncpg.Record (which lacks .get()) and dict."""
    if record is None:
        return default
    if isinstance(record, dict):
        return record.get(key, default)
    try:
        if key in record:
            return record[key]
        return default
    except Exception:
        try:
            return record[key]
        except Exception:
            return default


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

        DO $$
        DECLARE
            r RECORD;
        BEGIN
            IF EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = 'translations_cache'
                  AND column_name = 'source_text_hash'
            ) AND NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = 'translations_cache'
                  AND column_name = 'source_hash'
            ) THEN
                ALTER TABLE translations_cache
                    RENAME COLUMN source_text_hash TO source_hash;
            ELSIF EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = 'translations_cache'
                  AND column_name = 'source_text_hash'
            ) THEN
                UPDATE translations_cache
                SET source_hash = COALESCE(source_hash, source_text_hash);
                FOR r IN
                    SELECT c.conname
                    FROM pg_constraint c
                    JOIN pg_attribute a
                      ON a.attrelid = c.conrelid
                     AND a.attname = 'source_text_hash'
                    WHERE c.conrelid = 'public.translations_cache'::regclass
                      AND a.attnum = ANY(c.conkey)
                LOOP
                    EXECUTE format(
                        'ALTER TABLE translations_cache DROP CONSTRAINT %I',
                        r.conname
                    );
                END LOOP;
                ALTER TABLE translations_cache DROP COLUMN source_text_hash;
            END IF;
        END $$;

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
            ADD COLUMN IF NOT EXISTS verify_status TEXT NOT NULL DEFAULT 'none',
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
            ADD COLUMN IF NOT EXISTS referral_counted BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS referrals_count INT NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS referral_rewards_given INT NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS vip_until TIMESTAMPTZ,
            ADD COLUMN IF NOT EXISTS is_lifetime_vip BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS vip_expiry_notified_at TIMESTAMPTZ,
            ADD COLUMN IF NOT EXISTS vip_filter_country TEXT,
            ADD COLUMN IF NOT EXISTS vip_filter_city TEXT,
            ADD COLUMN IF NOT EXISTS daily_views INT NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS daily_views_date DATE DEFAULT CURRENT_DATE,
            ADD COLUMN IF NOT EXISTS last_active_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            ADD COLUMN IF NOT EXISTS reminder_sent BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS last_nudge_at TIMESTAMPTZ,
            ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT NOW();

        ALTER TABLE likes_views
            ADD COLUMN IF NOT EXISTS message_text TEXT,
            ADD COLUMN IF NOT EXISTS voice_file_id TEXT,
            ADD COLUMN IF NOT EXISTS video_note_file_id TEXT,
            ADD COLUMN IF NOT EXISTS audio_file_id TEXT,
            ADD COLUMN IF NOT EXISTS is_seen_by_target BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS viewed_at TIMESTAMPTZ NOT NULL DEFAULT NOW();

        ALTER TABLE reports
            ADD COLUMN IF NOT EXISTS reported_id BIGINT REFERENCES users(user_id) ON DELETE CASCADE,
            ADD COLUMN IF NOT EXISTS reason TEXT,
            ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'pending',
            ADD COLUMN IF NOT EXISTS staff_notified_at TIMESTAMPTZ,
            ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT NOW();

        ALTER TABLE translations_cache
            ADD COLUMN IF NOT EXISTS source_hash TEXT;
        ALTER TABLE translations_cache
            ALTER COLUMN source_hash SET NOT NULL;

        ALTER TABLE payments
            ADD COLUMN IF NOT EXISTS tariff TEXT,
            ADD COLUMN IF NOT EXISTS days INT NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS amount INT NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'paid',
            ADD COLUMN IF NOT EXISTS staff_notified_at TIMESTAMPTZ,
            ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            ADD COLUMN IF NOT EXISTS refund_deadline TIMESTAMPTZ NOT NULL DEFAULT NOW();

        ALTER TABLE users ALTER COLUMN reg_step SET DEFAULT 'lang';
        ALTER TABLE users ALTER COLUMN target_gender SET DEFAULT 'ALL';
        UPDATE users SET reg_step = 'lang' WHERE reg_step = 'lang_rules';
        UPDATE users SET gender = CASE LOWER(gender)
            WHEN 'male' THEN 'M' WHEN 'female' THEN 'F' ELSE gender END
        WHERE LOWER(gender) IN ('male', 'female');
        UPDATE users SET target_gender = CASE LOWER(target_gender)
            WHEN 'male' THEN 'M' WHEN 'female' THEN 'F' WHEN 'all' THEN 'ALL'
            ELSE target_gender END
        WHERE LOWER(target_gender) IN ('male', 'female', 'all');

        -- Миграция устаревшего флага referred_by = -1 на referral_counted
        UPDATE users
        SET referral_counted = TRUE, referred_by = NULL
        WHERE referred_by = -1;

        -- Синхронизация verify_status и очистка зависших verify_pending без видео
        UPDATE users
        SET verify_status = 'approved', verify_pending = FALSE
        WHERE is_verified = TRUE AND verify_status != 'approved';

        UPDATE users
        SET verify_pending = FALSE, verify_status = 'none'
        WHERE verify_pending = TRUE AND verify_video_id IS NULL;

        -- Перенос существующих актуальных pending-кружков в verification_requests (без дублей)
        INSERT INTO verification_requests (user_id, video_note_file_id, status, submitted_at, created_at, updated_at)
        SELECT u.user_id, u.verify_video_id, 'pending', u.last_active_at, u.created_at, NOW()
        FROM users u
        WHERE u.verify_pending = TRUE
          AND u.verify_video_id IS NOT NULL
          AND u.is_verified = FALSE
          AND u.is_banned = FALSE
          AND NOT EXISTS (
              SELECT 1 FROM verification_requests vr
              WHERE vr.user_id = u.user_id AND vr.status = 'pending'
          );

        UPDATE users
        SET verify_status = 'pending'
        WHERE verify_pending = TRUE AND verify_video_id IS NOT NULL AND is_verified = FALSE;

        CREATE UNIQUE INDEX IF NOT EXISTS idx_users_media_unique
            ON users(media_unique_id) WHERE media_unique_id IS NOT NULL;
        CREATE UNIQUE INDEX IF NOT EXISTS idx_users_ref_code
            ON users(ref_code) WHERE ref_code IS NOT NULL;
        CREATE INDEX IF NOT EXISTS idx_users_active_search
            ON users(is_active, is_banned, age, gender, lang, country_code);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_ver_req_active_pending
            ON verification_requests(user_id) WHERE status = 'pending';
        CREATE INDEX IF NOT EXISTS idx_ver_req_queue
            ON verification_requests(status, submitted_at ASC, id ASC);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_lv_viewer_target
            ON likes_views(viewer_id, target_id);
        CREATE INDEX IF NOT EXISTS idx_lv_target_action
            ON likes_views(target_id, action, viewed_at DESC);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_payments_charge_id
            ON payments(telegram_payment_charge_id);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_reports_reporter_reported
            ON reports(reporter_id, reported_id);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_translation_source_target
            ON translations_cache(source_hash, target_lang);
        """)
        # Отдельный параметризованный запрос (asyncpg запрещает $1 в multi-statement execute)
        await conn.execute(
            """
            UPDATE users
            SET referral_rewards_given = GREATEST(referral_rewards_given, referrals_count / $1::int)
            WHERE referrals_count >= $1::int AND referral_rewards_given = 0
            """,
            int(config.REFERRAL_REWARD_STEP),
        )
    return pool


async def close_db() -> None:
    if pool:
        await pool.close()


def generate_ref_code(length: int = 5) -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(random.choices(alphabet, k=length))


def is_vip_record(user: Optional[Any]) -> bool:
    if not user:
        return False
    user_id = rec_get(user, "user_id")
    if user_id == config.ADMIN_ID and config.ADMIN_ID:
        return True
    if rec_get(user, "is_lifetime_vip"):
        return True
    vip_until = rec_get(user, "vip_until")
    if vip_until:
        if vip_until.tzinfo is None:
            vip_until = vip_until.replace(tzinfo=timezone.utc)
        if vip_until.astimezone(timezone.utc) > datetime.now(timezone.utc):
            return True
    return False


def is_user_banned(user: Optional[Any]) -> bool:
    if not user or not rec_get(user, "is_banned"):
        return False
    until = rec_get(user, "banned_until")
    if until is None:
        return True
    if until.tzinfo is None:
        until = until.replace(tzinfo=timezone.utc)
    return until.astimezone(timezone.utc) > datetime.now(timezone.utc)


is_user_vip = is_vip_record
is_vip = is_vip_record


def parse_ban_duration(raw: str) -> Optional[timedelta]:
    text = raw.strip().lower()
    if text == "0" or any(w in text for w in ("навсегда", "вечн", "perm", "forever")):
        return None
    m = re.fullmatch(r"(\d+)\s*(.*)", text)
    if not m:
        raise ValueError("Enter a duration such as '7 days', '1 hour', or 'forever'")
    val = int(m.group(1))
    unit = m.group(2).strip()
    if val <= 0:
        raise ValueError("Duration must be greater than zero")
    if unit.startswith(("час", "ч", "hour")) or unit in {"h", "hr", "hrs"}:
        return timedelta(hours=max(1, val))
    if unit.startswith(("мин", "minute", "min")) or unit == "m":
        return timedelta(minutes=max(1, val))
    if not unit or unit.startswith(("д", "day")) or unit == "d":
        return timedelta(days=val)
    raise ValueError("Unsupported duration unit")


async def get_user(user_id: int) -> Optional[asyncpg.Record]:
    return await pool.fetchrow("SELECT * FROM users WHERE user_id = $1", user_id)


async def sync_username_and_activity(user_id: int, username: Optional[str]) -> Optional[asyncpg.Record]:
    # Автоматически снимаем истекший временный бан и восстанавливаем активность только для завершённых анкет
    return await pool.fetchrow(
        """
        UPDATE users
        SET username = $2,
            last_active_at = NOW(),
            is_banned = CASE
                WHEN is_banned = TRUE AND banned_until IS NOT NULL AND banned_until <= NOW()
                THEN FALSE
                ELSE is_banned
            END,
            is_active = CASE
                WHEN is_banned = TRUE AND banned_until IS NOT NULL AND banned_until <= NOW()
                     AND reg_step = 'completed'
                THEN TRUE
                ELSE is_active
            END,
            ban_reason = CASE
                WHEN is_banned = TRUE AND banned_until IS NOT NULL AND banned_until <= NOW()
                THEN NULL
                ELSE ban_reason
            END,
            banned_until = CASE
                WHEN is_banned = TRUE AND banned_until IS NOT NULL AND banned_until <= NOW()
                THEN NULL
                ELSE banned_until
            END
        WHERE user_id = $1
        RETURNING *
        """,
        user_id, username,
    )


async def find_user_by_query(q: str) -> Optional[asyncpg.Record]:
    clean = q.strip().lstrip("@")
    if not clean:
        return None
    if clean.isdigit():
        return await pool.fetchrow("SELECT * FROM users WHERE user_id = $1", int(clean))
    return await pool.fetchrow("SELECT * FROM users WHERE LOWER(username) = LOWER($1)", clean)


async def ensure_ref_code(user_id: int) -> str:
    existing = await pool.fetchval("SELECT ref_code FROM users WHERE user_id = $1", user_id)
    if existing:
        return existing
    for _ in range(12):
        code = generate_ref_code(6)
        try:
            updated = await pool.fetchval(
                """
                UPDATE users
                SET ref_code = $2
                WHERE user_id = $1 AND ref_code IS NULL
                RETURNING ref_code
                """,
                user_id, code,
            )
            if updated:
                return updated
            existing = await pool.fetchval("SELECT ref_code FROM users WHERE user_id = $1", user_id)
            if existing:
                return existing
        except asyncpg.UniqueViolationError:
            continue
    return str(user_id)


async def ensure_user(user_id: int, username: Optional[str], ref_code_arg: Optional[str] = None) -> asyncpg.Record:
    user = await get_user(user_id)
    if user:
        return user
    referred_by = None
    if ref_code_arg:
        inviter = await pool.fetchrow(
            "SELECT user_id FROM users WHERE ref_code = $1 AND is_banned = FALSE",
            ref_code_arg.strip(),
        )
        if inviter and inviter["user_id"] != user_id:
            referred_by = inviter["user_id"]

    code = generate_ref_code(6)
    for _ in range(10):
        exists = await pool.fetchval("SELECT 1 FROM users WHERE ref_code = $1", code)
        if not exists:
            break
        code = generate_ref_code(6)

    role = "admin" if user_id == config.ADMIN_ID and config.ADMIN_ID else "user"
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
    invalid = set(fields.keys()) - ALLOWED_USER_FIELDS
    if invalid:
        raise ValueError(f"Unsupported user fields: {sorted(invalid)}")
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


# --- Верификация кружочками (draft / pending / approved / rejected / superseded) ---
async def save_verify_draft(user_id: int, video_note_file_id: str) -> asyncpg.Record:
    """Сохраняет кружок как черновик (draft), НЕ отправляя его в очередь модерации."""
    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                """
                UPDATE verification_requests
                SET status = 'superseded', updated_at = NOW()
                WHERE user_id = $1 AND status = 'draft'
                """,
                user_id,
            )
            draft = await conn.fetchrow(
                """
                INSERT INTO verification_requests (user_id, video_note_file_id, status)
                VALUES ($1, $2, 'draft')
                RETURNING *
                """,
                user_id, video_note_file_id,
            )
            await conn.execute(
                """
                UPDATE users
                SET verify_video_id = CASE
                        WHEN verify_status IN ('pending', 'approved') THEN verify_video_id
                        ELSE $2
                    END,
                    verify_status = CASE
                        WHEN verify_status IN ('pending', 'approved') THEN verify_status
                        ELSE 'draft'
                    END,
                    verify_pending = CASE
                        WHEN verify_status = 'pending' THEN TRUE
                        ELSE FALSE
                    END
                WHERE user_id = $1
                """,
                user_id, video_note_file_id,
            )
            return draft


async def get_latest_verify_draft(user_id: int) -> Optional[asyncpg.Record]:
    return await pool.fetchrow(
        """
        SELECT * FROM verification_requests
        WHERE user_id = $1 AND status = 'draft'
        ORDER BY updated_at DESC, id DESC
        LIMIT 1
        """,
        user_id,
    )


async def submit_verify_request(user_id: int, request_id: Optional[int] = None) -> Optional[asyncpg.Record]:
    """Переводит черновик в очередь модерации (pending), закрывая прошлые pending-заявки пользователя."""
    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.fetchval("SELECT user_id FROM users WHERE user_id = $1 FOR UPDATE", user_id)
            if request_id is not None:
                target = await conn.fetchrow(
                    """
                    SELECT * FROM verification_requests
                    WHERE id = $1 AND user_id = $2 AND status = 'draft'
                    FOR UPDATE
                    """,
                    request_id, user_id,
                )
            else:
                target = await conn.fetchrow(
                    """
                    SELECT * FROM verification_requests
                    WHERE user_id = $1 AND status = 'draft'
                    ORDER BY updated_at DESC, id DESC
                    LIMIT 1
                    FOR UPDATE
                    """,
                    user_id,
                )
            if not target:
                return None

            # Закрываем старые pending и остальные черновики, чтобы они не всплывали повторно
            await conn.execute(
                """
                UPDATE verification_requests
                SET status = 'superseded', updated_at = NOW()
                WHERE user_id = $1
                  AND id != $2
                  AND status IN ('draft', 'pending')
                """,
                user_id, target["id"],
            )

            submitted = await conn.fetchrow(
                """
                UPDATE verification_requests
                SET status = 'pending',
                    submitted_at = NOW(),
                    updated_at = NOW(),
                    staff_notified_at = NULL
                WHERE id = $1
                RETURNING *
                """,
                target["id"],
            )
            await conn.execute(
                """
                UPDATE users
                SET verify_video_id = $2,
                    is_verified = FALSE,
                    verify_pending = TRUE,
                    verify_status = 'pending'
                WHERE user_id = $1
                """,
                user_id, submitted["video_note_file_id"],
            )
            return submitted


async def cancel_user_verifications(user_id: int, reset_verified: bool = False) -> None:
    """Закрывает все активные draft/pending заявки пользователя (например, при смене пола)."""
    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                """
                UPDATE verification_requests
                SET status = 'superseded', updated_at = NOW()
                WHERE user_id = $1 AND status IN ('draft', 'pending')
                """,
                user_id,
            )
            if reset_verified:
                await conn.execute(
                    """
                    UPDATE users
                    SET is_verified = FALSE,
                        verify_pending = FALSE,
                        verify_status = 'none',
                        verify_video_id = NULL
                    WHERE user_id = $1
                    """,
                    user_id,
                )
            else:
                await conn.execute(
                    """
                    UPDATE users
                    SET verify_pending = FALSE,
                        verify_status = CASE WHEN is_verified THEN 'approved' ELSE 'none' END
                    WHERE user_id = $1
                    """,
                    user_id,
                )


async def get_next_pending_verify() -> Optional[asyncpg.Record]:
    """Идемпотентная выборка самой ранней актуальной pending-заявки (FIFO по submitted_at)."""
    return await pool.fetchrow(
        """
        SELECT vr.id AS request_id,
               vr.user_id,
               vr.video_note_file_id,
               vr.submitted_at,
               u.username,
               u.name,
               u.age,
               u.gender,
               u.photo_id,
               u.lang
        FROM verification_requests vr
        JOIN users u ON u.user_id = vr.user_id
        WHERE vr.status = 'pending'
          AND u.is_banned = FALSE
        ORDER BY vr.submitted_at ASC NULLS LAST, vr.id ASC
        LIMIT 1
        """
    )


async def count_pending_verifications() -> int:
    val = await pool.fetchval(
        """
        SELECT COUNT(*)
        FROM verification_requests vr
        JOIN users u ON u.user_id = vr.user_id
        WHERE vr.status = 'pending' AND u.is_banned = FALSE
        """
    )
    return int(val or 0)


async def resolve_verify_request(
    request_id: int,
    decision: str,
    staff_id: int,
    note: Optional[str] = None,
) -> Optional[asyncpg.Record]:
    """Атомарно закрывает pending-заявку (approved/rejected). Возвращает None, если уже обработана/заменена."""
    if decision not in {"approved", "rejected"}:
        raise ValueError(f"Unsupported verification decision: {decision}")
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                """
                UPDATE verification_requests
                SET status = $2,
                    reviewed_by = $3,
                    reviewed_at = NOW(),
                    updated_at = NOW(),
                    review_note = $4
                WHERE id = $1 AND status = 'pending'
                RETURNING *
                """,
                request_id, decision, staff_id, note,
            )
            if not row:
                return None
            if decision == "approved":
                await conn.execute(
                    """
                    UPDATE users
                    SET is_verified = TRUE,
                        verify_pending = FALSE,
                        verify_status = 'approved',
                        verify_video_id = $2
                    WHERE user_id = $1
                    """,
                    row["user_id"], row["video_note_file_id"],
                )
            else:
                await conn.execute(
                    """
                    UPDATE users
                    SET is_verified = FALSE,
                        verify_pending = FALSE,
                        verify_status = 'rejected'
                    WHERE user_id = $1
                    """,
                    row["user_id"],
                )
            return row


async def claim_verify_notification(request_id: int) -> bool:
    row = await pool.fetchval(
        """
        UPDATE verification_requests
        SET staff_notified_at = NOW()
        WHERE id = $1 AND status = 'pending' AND staff_notified_at IS NULL
        RETURNING id
        """,
        request_id,
    )
    return row is not None


async def grant_vip_days(user_id: int, days: int, lifetime: bool = False) -> None:
    if lifetime:
        await pool.execute(
            "UPDATE users SET is_lifetime_vip = TRUE, vip_expiry_notified_at = NULL WHERE user_id = $1",
            user_id,
        )
        return
    await pool.execute(
        """
        UPDATE users
        SET vip_until = GREATEST(COALESCE(vip_until, NOW()), NOW()) + ($2::int * INTERVAL '1 day'),
            vip_expiry_notified_at = NULL
        WHERE user_id = $1
        """,
        user_id, int(days),
    )


async def apply_vip_payment(
    user_id: int,
    charge_id: str,
    tariff: str,
    amount: int,
    days: int,
    lifetime: bool = False,
) -> Optional[asyncpg.Record]:
    async with pool.acquire() as conn:
        async with conn.transaction():
            payment = await conn.fetchrow(
                """
                INSERT INTO payments (
                    user_id, telegram_payment_charge_id, tariff, days, amount, status, refund_deadline
                )
                VALUES ($1, $2, $3, $4, $5, 'paid', NOW() + ($6::int * INTERVAL '1 hour'))
                ON CONFLICT (telegram_payment_charge_id) DO NOTHING
                RETURNING id
                """,
                user_id, charge_id, tariff, days, amount, config.REFUND_WINDOW_HOURS,
            )
            if payment:
                if lifetime:
                    await conn.execute(
                        "UPDATE users SET is_lifetime_vip = TRUE, vip_expiry_notified_at = NULL WHERE user_id = $1",
                        user_id,
                    )
                else:
                    await conn.execute(
                        """
                        UPDATE users
                        SET vip_until = GREATEST(COALESCE(vip_until, NOW()), NOW()) + ($2::int * INTERVAL '1 day'),
                            vip_expiry_notified_at = NULL
                        WHERE user_id = $1
                        """,
                        user_id, int(days),
                    )
            else:
                existing = await conn.fetchrow(
                    "SELECT user_id FROM payments WHERE telegram_payment_charge_id = $1",
                    charge_id,
                )
                if not existing or existing["user_id"] != user_id:
                    raise ValueError("Payment charge ID is already associated with another user")
            return await conn.fetchrow("SELECT * FROM users WHERE user_id = $1", user_id)


async def get_user_payments(user_id: int) -> list[asyncpg.Record]:
    return await pool.fetch(
        """
        SELECT id, tariff, days, amount, status, created_at, refund_deadline
        FROM payments
        WHERE user_id = $1
        ORDER BY created_at DESC
        """,
        user_id,
    )


async def get_pending_refunds() -> list[asyncpg.Record]:
    return await pool.fetch(
        """
        SELECT id, user_id, tariff, days, amount, status, telegram_payment_charge_id, created_at, refund_deadline
        FROM payments
        WHERE status IN ('pending_refund', 'refund_requested')
        ORDER BY created_at ASC, id ASC
        """
    )


async def set_payment_status(payment_id: int, status: str) -> None:
    if status not in ALLOWED_PAYMENT_STATUSES:
        raise ValueError(f"Unsupported payment status: {status}")
    await pool.execute("UPDATE payments SET status = $2 WHERE id = $1", payment_id, status)


async def request_payment_refund(user_id: int, payment_id: int) -> Optional[asyncpg.Record]:
    return await pool.fetchrow(
        """
        UPDATE payments
        SET status = 'pending_refund',
            staff_notified_at = NULL
        WHERE id = $1
          AND user_id = $2
          AND status = 'paid'
          AND refund_deadline > NOW()
        RETURNING id, amount, tariff
        """,
        payment_id, user_id,
    )


async def claim_payment_refund_notification(payment_id: int) -> bool:
    row = await pool.fetchval(
        """
        UPDATE payments
        SET staff_notified_at = NOW()
        WHERE id = $1
          AND status IN ('pending_refund', 'refund_requested')
          AND staff_notified_at IS NULL
        RETURNING id
        """,
        payment_id,
    )
    return row is not None


async def claim_payment_for_refund(payment_id: int) -> Optional[Dict[str, Any]]:
    """Атомарно переводит платёж в refund_processing, чтобы исключить двойной вызов refund_star_payment."""
    async with pool.acquire() as conn:
        async with conn.transaction():
            prev = await conn.fetchrow("SELECT * FROM payments WHERE id = $1 FOR UPDATE", payment_id)
            if not prev or prev["status"] not in {"paid", "pending_refund", "refund_requested"}:
                return None
            prev_status = prev["status"]
            await conn.execute(
                "UPDATE payments SET status = 'refund_processing' WHERE id = $1",
                payment_id,
            )
            data = dict(prev)
            data["prev_status"] = prev_status
            return data


async def revert_payment_refund_processing(payment_id: int, prev_status: str) -> None:
    safe_status = prev_status if prev_status in {"paid", "pending_refund", "refund_requested"} else "pending_refund"
    await pool.execute(
        "UPDATE payments SET status = $2 WHERE id = $1 AND status = 'refund_processing'",
        payment_id, safe_status,
    )


async def finalize_payment_refund(payment_id: int) -> Optional[asyncpg.Record]:
    """Помечает платёж refunded и корректирует VIP-срок пользователя в одной транзакции."""
    async with pool.acquire() as conn:
        async with conn.transaction():
            pay = await conn.fetchrow(
                """
                UPDATE payments
                SET status = 'refunded'
                WHERE id = $1 AND status = 'refund_processing'
                RETURNING *
                """,
                payment_id,
            )
            if not pay:
                return None
            if pay["days"] and pay["days"] > 0:
                await conn.execute(
                    """
                    UPDATE users
                    SET vip_until = CASE
                        WHEN vip_until > NOW()
                        THEN GREATEST(NOW(), vip_until - ($2::int * INTERVAL '1 day'))
                        ELSE vip_until
                    END
                    WHERE user_id = $1
                    """,
                    pay["user_id"], int(pay["days"]),
                )
            if pay["tariff"] == "forever":
                await conn.execute(
                    """
                    UPDATE users
                    SET is_lifetime_vip = EXISTS (
                        SELECT 1 FROM payments
                        WHERE user_id = $1 AND id != $2
                          AND tariff = 'forever' AND status = 'paid'
                    )
                    WHERE user_id = $1
                    """,
                    pay["user_id"], pay["id"],
                )
            return pay


async def reject_payment_refund(payment_id: int) -> Optional[asyncpg.Record]:
    """Отклоняет запрос на возврат, чтобы платёж не зависал в pending_refund."""
    return await pool.fetchrow(
        """
        UPDATE payments
        SET status = 'rejected_refund'
        WHERE id = $1 AND status IN ('pending_refund', 'refund_requested')
        RETURNING *
        """,
        payment_id,
    )


async def get_expired_vips_to_notify(limit: int = 100) -> list[asyncpg.Record]:
    return await pool.fetch(
        """
        SELECT user_id, lang
        FROM users
        WHERE is_lifetime_vip = FALSE
          AND vip_until IS NOT NULL
          AND vip_until <= NOW()
          AND vip_expiry_notified_at IS NULL
          AND is_banned = FALSE
        ORDER BY vip_until ASC
        LIMIT $1
        """,
        limit,
    )


async def mark_vip_expiry_notified(user_id: int) -> None:
    await pool.execute(
        """
        UPDATE users
        SET vip_expiry_notified_at = NOW(),
            vip_filter_country = NULL
        WHERE user_id = $1
          AND is_lifetime_vip = FALSE
          AND vip_until <= NOW()
        """,
        user_id,
    )


async def get_incoming_likes(user_id: int) -> list[asyncpg.Record]:
    return await pool.fetch(
        """
        SELECT
            u.user_id, u.username, u.lang, u.name, u.age, u.gender,
            u.is_verified, u.is_lifetime_vip, u.vip_until, u.country_code,
            u.city, u.last_active_at, u.bio, u.photo_id AS photo_file_id,
            lv.action, lv.message_text,
            CASE
                WHEN lv.audio_file_id IS NOT NULL THEN 'audio'
                WHEN lv.video_note_file_id IS NOT NULL THEN 'video_note'
                WHEN lv.voice_file_id IS NOT NULL THEN 'voice'
                ELSE NULL
            END AS media_type,
            COALESCE(lv.audio_file_id, lv.video_note_file_id, lv.voice_file_id) AS media_file_id
        FROM likes_views lv
        JOIN users u ON u.user_id = lv.viewer_id
        WHERE lv.target_id = $1
          AND lv.action IN ('like', 'superlike', 'matched')
          AND lv.is_seen_by_target = FALSE
          AND (
              lv.action = 'superlike'
              OR lv.viewed_at <= NOW() - INTERVAL '3 hours'
          )
        ORDER BY lv.viewed_at DESC
        """,
        user_id,
    )


async def mark_like_seen(viewer_id: int, target_id: int) -> None:
    await pool.execute(
        """
        UPDATE likes_views
        SET is_seen_by_target = TRUE
        WHERE viewer_id = $1 AND target_id = $2
        """,
        viewer_id, target_id,
    )


async def record_interaction(viewer_id: int, target_id: int, action: str) -> bool:
    if action not in {"like", "skip"}:
        raise ValueError(f"Unsupported interaction action: {action}")
    async with pool.acquire() as conn:
        async with conn.transaction():
            reverse = await conn.fetchrow(
                "SELECT action FROM likes_views WHERE viewer_id = $1 AND target_id = $2",
                target_id, viewer_id,
            )
            await conn.execute(
                """
                INSERT INTO likes_views (viewer_id, target_id, action)
                VALUES ($1, $2, $3)
                ON CONFLICT (viewer_id, target_id)
                DO UPDATE SET action = EXCLUDED.action, viewed_at = NOW()
                """,
                viewer_id, target_id, action,
            )
            is_match = action == "like" and reverse and reverse["action"] in ("like", "superlike", "matched")
            if is_match:
                await conn.execute(
                    """
                    UPDATE likes_views SET action = 'matched'
                    WHERE (viewer_id = $1 AND target_id = $2)
                       OR (viewer_id = $2 AND target_id = $1)
                    """,
                    viewer_id, target_id,
                )
            return bool(is_match)


async def add_report(reporter_id: int, reported_id: int, reason: str) -> Optional[asyncpg.Record]:
    """Создаёт или обновляет жалобу. Сбрасывает staff_notified_at только если жалоба не была уже pending."""
    return await pool.fetchrow(
        """
        INSERT INTO reports (reporter_id, reported_id, reason, status, staff_notified_at, created_at)
        VALUES ($1, $2, $3, 'pending', NULL, NOW())
        ON CONFLICT (reporter_id, reported_id)
        DO UPDATE SET
            reason = EXCLUDED.reason,
            staff_notified_at = CASE
                WHEN reports.status = 'pending' THEN reports.staff_notified_at
                ELSE NULL
            END,
            status = 'pending',
            created_at = NOW()
        RETURNING id, (staff_notified_at IS NULL) AS should_notify
        """,
        reporter_id, reported_id, (reason or "Жалоба")[:300],
    )


async def claim_report_notification(report_id: int) -> bool:
    row = await pool.fetchval(
        """
        UPDATE reports
        SET staff_notified_at = NOW()
        WHERE id = $1 AND status = 'pending' AND staff_notified_at IS NULL
        RETURNING id
        """,
        report_id,
    )
    return row is not None


async def get_staff_ids(exclude_user_id: Optional[int] = None) -> list[int]:
    ids: set[int] = set()
    if config.ADMIN_ID:
        ids.add(config.ADMIN_ID)
    rows = await pool.fetch("SELECT user_id FROM users WHERE role = 'moderator' AND is_banned = FALSE")
    for r in rows:
        ids.add(r["user_id"])
    if exclude_user_id is not None:
        ids.discard(exclude_user_id)
    return sorted(ids)


async def process_referral_completion(new_user_id: int) -> Optional[Dict[str, Any]]:
    """Атомарно засчитывает реферала после завершения анкеты с фото и пересчитывает VIP-награду."""
    step = max(1, int(config.REFERRAL_REWARD_STEP))
    reward_days = max(1, int(config.REFERRAL_REWARD_DAYS))
    async with pool.acquire() as conn:
        async with conn.transaction():
            inviter_id = await conn.fetchval(
                """
                UPDATE users
                SET referral_counted = TRUE
                WHERE user_id = $1
                  AND reg_step = 'completed'
                  AND photo_id IS NOT NULL
                  AND media_unique_id IS NOT NULL
                  AND is_banned = FALSE
                  AND referral_counted = FALSE
                  AND referred_by IS NOT NULL
                  AND referred_by > 0
                  AND referred_by != user_id
                RETURNING referred_by
                """,
                new_user_id,
            )
            if not inviter_id:
                return None

            inviter = await conn.fetchrow(
                """
                UPDATE users
                SET referrals_count = referrals_count + 1
                WHERE user_id = $1 AND is_banned = FALSE
                RETURNING user_id, lang, referrals_count, referral_rewards_given
                """,
                inviter_id,
            )
            if not inviter:
                return None

            count = int(inviter["referrals_count"] or 0)
            given = int(inviter["referral_rewards_given"] or 0)
            earned_tiers = count // step
            new_tiers = earned_tiers - given
            if new_tiers > 0:
                days = new_tiers * reward_days
                await conn.execute(
                    """
                    UPDATE users
                    SET vip_until = GREATEST(COALESCE(vip_until, NOW()), NOW()) + ($2::int * INTERVAL '1 day'),
                        vip_expiry_notified_at = NULL,
                        referral_rewards_given = $3
                    WHERE user_id = $1
                    """,
                    inviter_id, days, earned_tiers,
                )
                return {
                    "inviter_id": inviter_id,
                    "lang": inviter["lang"] or "ru",
                    "count": count,
                    "days": days,
                }
            return None


async def recalculate_referral_rewards(inviter_id: int) -> Optional[Dict[str, Any]]:
    """Пересчитывает невыданные реферальные VIP-награды для пригласившего."""
    step = max(1, int(config.REFERRAL_REWARD_STEP))
    reward_days = max(1, int(config.REFERRAL_REWARD_DAYS))
    async with pool.acquire() as conn:
        async with conn.transaction():
            inviter = await conn.fetchrow(
                """
                SELECT user_id, lang, referrals_count, referral_rewards_given
                FROM users
                WHERE user_id = $1 AND is_banned = FALSE
                FOR UPDATE
                """,
                inviter_id,
            )
            if not inviter:
                return None
            count = int(inviter["referrals_count"] or 0)
            given = int(inviter["referral_rewards_given"] or 0)
            earned_tiers = count // step
            new_tiers = earned_tiers - given
            if new_tiers <= 0:
                return None
            days = new_tiers * reward_days
            await conn.execute(
                """
                UPDATE users
                SET vip_until = GREATEST(COALESCE(vip_until, NOW()), NOW()) + ($2::int * INTERVAL '1 day'),
                    vip_expiry_notified_at = NULL,
                    referral_rewards_given = $3
                WHERE user_id = $1
                """,
                inviter_id, days, earned_tiers,
            )
            return {
                "inviter_id": inviter_id,
                "lang": inviter["lang"] or "ru",
                "count": count,
                "days": days,
            }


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
