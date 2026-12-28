import asyncpg
import hashlib
import random
import string
from datetime import datetime, timedelta, timezone, date
from pathlib import Path
from typing import Optional, Dict, Any, List

import config

pool: Optional[asyncpg.Pool] = None


def generate_ref_code(length: int = 5) -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(random.choice(alphabet) for _ in range(length))


async def init_db() -> asyncpg.Pool:
    global pool
    dsn = config.DATABASE_URL
    if "neon.tech" in dsn and "sslmode=" not in dsn:
        sep = "&" if "?" in dsn else "?"
        dsn = f"{dsn}{sep}sslmode=require"
    pool = await asyncpg.create_pool(dsn=dsn, min_size=1, max_size=5, command_timeout=30)
    schema_path = Path(__file__).parent / "schema.sql"
    schema_sql = schema_path.read_text(encoding="utf-8")
    async with pool.acquire() as conn:
        await conn.execute(schema_sql)
    return pool


async def close_db() -> None:
    global pool
    if pool:
        await pool.close()
        pool = None


def is_user_vip(user: Dict[str, Any]) -> bool:
    if not user:
        return False
    if user.get("is_lifetime_vip"):
        return True
    vip_until = user.get("vip_until")
    if vip_until is None:
        return False
    if vip_until.tzinfo is None:
        vip_until = vip_until.replace(tzinfo=timezone.utc)
    return vip_until > datetime.now(timezone.utc)


def is_user_banned(user: Dict[str, Any]) -> bool:
    if not user:
        return False
    if user.get("is_perm_banned"):
        return True
    banned_until = user.get("banned_until")
    if banned_until is None:
        return False
    if banned_until.tzinfo is None:
        banned_until = banned_until.replace(tzinfo=timezone.utc)
    return banned_until > datetime.now(timezone.utc)


async def get_user(user_id: int) -> Optional[Dict[str, Any]]:
    async with pool.acquire() as conn:
        row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1", user_id)
        return dict(row) if row else None


async def get_user_by_identifier(identifier: str) -> Optional[Dict[str, Any]]:
    ident = identifier.strip().lstrip("@")
    async with pool.acquire() as conn:
        if ident.isdigit():
            row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1", int(ident))
        else:
            row = await conn.fetchrow("SELECT * FROM users WHERE LOWER(username) = LOWER($1)", ident)
        return dict(row) if row else None


async def get_user_by_ref_code(code: str) -> Optional[Dict[str, Any]]:
    async with pool.acquire() as conn:
        row = await conn.fetchrow("SELECT * FROM users WHERE ref_code = $1", code.strip())
        return dict(row) if row else None


async def ensure_user(user_id: int, username: Optional[str], referred_by: Optional[int] = None) -> Dict[str, Any]:
    async with pool.acquire() as conn:
        existing = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1", user_id)
        if existing:
            return dict(existing)

        ref_code = generate_ref_code(5)
        for _ in range(10):
            exists = await conn.fetchval("SELECT 1 FROM users WHERE ref_code = $1", ref_code)
            if not exists:
                break
            ref_code = generate_ref_code(5)

        if referred_by == user_id:
            referred_by = None
        if referred_by is not None:
            ref_exists = await conn.fetchval("SELECT 1 FROM users WHERE user_id = $1", referred_by)
            if not ref_exists:
                referred_by = None

        role = "admin" if user_id == config.ADMIN_ID else "user"
        row = await conn.fetchrow(
            """
            INSERT INTO users (user_id, username, role, ref_code, referred_by, reg_step, last_active_at)
            VALUES ($1, $2, $3, $4, $5, 'lang_rules', NOW())
            RETURNING *
            """,
            user_id,
            username,
            role,
            ref_code,
            referred_by,
        )
        return dict(row)


async def sync_username_and_activity(user_id: int, username: Optional[str]) -> Optional[Dict[str, Any]]:
    async with pool.acquire() as conn:
        row = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1", user_id)
        if not row:
            return None
        if row["username"] != username:
            row = await conn.fetchrow(
                """
                UPDATE users
                SET username = $2, last_active_at = NOW(), reminder_sent = FALSE
                WHERE user_id = $1
                RETURNING *
                """,
                user_id,
                username,
            )
        else:
            row = await conn.fetchrow(
                """
                UPDATE users
                SET last_active_at = NOW(), reminder_sent = FALSE
                WHERE user_id = $1
                RETURNING *
                """,
                user_id,
            )
        return dict(row)


async def update_user(user_id: int, **fields: Any) -> Optional[Dict[str, Any]]:
    if not fields:
        return await get_user(user_id)
    cols = []
    vals = []
    idx = 2
    for key, val in fields.items():
        cols.append(f"{key} = ${idx}")
        vals.append(val)
        idx += 1
    query = f"UPDATE users SET {', '.join(cols)} WHERE user_id = $1 RETURNING *"
    async with pool.acquire() as conn:
        row = await conn.fetchrow(query, user_id, *vals)
        return dict(row) if row else None


async def is_photo_unique_available(file_unique_id: str, exclude_user_id: int) -> bool:
    async with pool.acquire() as conn:
        exists = await conn.fetchval(
            "SELECT 1 FROM users WHERE photo_unique_id = $1 AND user_id != $2",
            file_unique_id,
            exclude_user_id,
        )
        return not bool(exists)


async def credit_referral_if_eligible(new_user_id: int) -> Optional[Dict[str, Any]]:
    async with pool.acquire() as conn:
        user = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1", new_user_id)
        if not user or not user["referred_by"]:
            return None
        referrer_id = user["referred_by"]
        referrer = await conn.fetchrow("SELECT * FROM users WHERE user_id = $1", referrer_id)
        if not referrer:
            return None

        new_count = referrer["ref_count_valid"] + 1
        reward_step = referrer["ref_reward_step"]
        granted_days = 0
        new_step = reward_step

        if new_count // config.REF_REQUIRED > reward_step:
            steps_to_grant = (new_count // config.REF_REQUIRED) - reward_step
            granted_days = steps_to_grant * config.REF_REWARD_DAYS
            new_step = new_count // config.REF_REQUIRED
            now = datetime.now(timezone.utc)
            base_time = referrer["vip_until"]
            if base_time is None or base_time < now:
                base_time = now
            new_vip_until = base_time + timedelta(days=granted_days)
            await conn.execute(
                """
                UPDATE users
                SET ref_count_valid = $2, ref_reward_step = $3, vip_until = $4
                WHERE user_id = $1
                """,
                referrer_id,
                new_count,
                new_step,
                new_vip_until,
            )
        else:
            await conn.execute(
                "UPDATE users SET ref_count_valid = $2 WHERE user_id = $1",
                referrer_id,
                new_count,
            )
        return {
            "referrer_id": referrer_id,
            "new_count": new_count,
            "granted_days": granted_days,
            "referrer_lang": referrer["lang"],
        }


async def reset_user_referrals(user_id: int) -> bool:
    async with pool.acquire() as conn:
        res = await conn.execute(
            "UPDATE users SET ref_count_valid = 0, ref_reward_step = 0 WHERE user_id = $1",
            user_id,
        )
        return res.endswith("1")


async def check_and_increment_daily_view(user: Dict[str, Any]) -> bool:
    if is_user_vip(user):
        return True
    today = date.today()
    limit = config.FEMALE_DAILY_LIMIT if user.get("gender") == "female" else config.MALE_DAILY_LIMIT
    used = user.get("daily_views_used") or 0
    last_date = user.get("daily_views_date")
    if last_date != today:
        used = 0
    if used >= limit:
        return False
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE users SET daily_views_used = $2, daily_views_date = $3 WHERE user_id = $1",
            user["user_id"],
            used + 1,
            today,
        )
    return True


async def get_cached_translation(text: str, target_lang: str) -> Optional[str]:
    h = hashlib.sha256(text.encode("utf-8")).hexdigest()
    async with pool.acquire() as conn:
        return await conn.fetchval(
            "SELECT translated_text FROM translations_cache WHERE source_text_hash = $1 AND target_lang = $2",
            h,
            target_lang,
        )


async def save_cached_translation(text: str, target_lang: str, translated: str) -> None:
    h = hashlib.sha256(text.encode("utf-8")).hexdigest()
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO translations_cache (source_text_hash, target_lang, translated_text)
            VALUES ($1, $2, $3)
            ON CONFLICT (source_text_hash, target_lang) DO NOTHING
            """,
            h,
            target_lang,
            translated,
        )


async def record_interaction(
    viewer_id: int,
    target_id: int,
    action: str,
    message_text: Optional[str] = None,
    media_type: Optional[str] = None,
    media_file_id: Optional[str] = None,
) -> bool:
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO likes_views (viewer_id, target_id, action, message_text, media_type, media_file_id, viewed_at, is_seen_by_target)
            VALUES ($1, $2, $3, $4, $5, $6, NOW(), FALSE)
            ON CONFLICT (viewer_id, target_id)
            DO UPDATE SET
                action = EXCLUDED.action,
                message_text = COALESCE(EXCLUDED.message_text, likes_views.message_text),
                media_type = COALESCE(EXCLUDED.media_type, likes_views.media_type),
                media_file_id = COALESCE(EXCLUDED.media_file_id, likes_views.media_file_id),
                viewed_at = NOW(),
                is_seen_by_target = CASE WHEN EXCLUDED.action IN ('like', 'superlike') THEN FALSE ELSE likes_views.is_seen_by_target END
            """,
            viewer_id,
            target_id,
            action,
            message_text,
            media_type,
            media_file_id,
        )
        if action in ("like", "superlike", "match"):
            reverse = await conn.fetchrow(
                "SELECT action FROM likes_views WHERE viewer_id = $1 AND target_id = $2",
                target_id,
                viewer_id,
            )
            if reverse and reverse["action"] in ("like", "superlike", "match"):
                await conn.execute(
                    "UPDATE likes_views SET action = 'match', is_seen_by_target = TRUE WHERE (viewer_id = $1 AND target_id = $2) OR (viewer_id = $2 AND target_id = $1)",
                    viewer_id,
                    target_id,
                )
                return True
        return False


async def get_last_viewed_target(viewer_id: int) -> Optional[Dict[str, Any]]:
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT u.*
            FROM likes_views lv
            JOIN users u ON u.user_id = lv.target_id
            WHERE lv.viewer_id = $1
            ORDER BY lv.viewed_at DESC
            LIMIT 1
            """,
            viewer_id,
        )
        return dict(row) if row else None


async def get_incoming_likes(target_id: int, limit: int = 50) -> List[Dict[str, Any]]:
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT lv.viewer_id, lv.action, lv.message_text, lv.media_type, lv.media_file_id, lv.viewed_at,
                   u.user_id, u.username, u.name, u.age, u.gender, u.bio, u.interests, u.city,
                   u.country_code, u.lang, u.photo_file_id, u.is_verified, u.last_active_at,
                   u.vip_until, u.is_lifetime_vip
            FROM likes_views lv
            JOIN users u ON u.user_id = lv.viewer_id
            WHERE lv.target_id = $1
              AND lv.action IN ('like', 'superlike')
              AND lv.is_seen_by_target = FALSE
              AND u.is_perm_banned = FALSE
              AND (u.banned_until IS NULL OR u.banned_until < NOW())
            ORDER BY (lv.action = 'superlike') DESC, lv.viewed_at DESC
            LIMIT $2
            """,
            target_id,
            limit,
        )
        return [dict(r) for r in rows]


async def mark_like_seen(viewer_id: int, target_id: int) -> None:
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE likes_views SET is_seen_by_target = TRUE WHERE viewer_id = $1 AND target_id = $2",
            viewer_id,
            target_id,
        )


async def add_report(reporter_id: int, target_id: int, reason: str) -> int:
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO reports (reporter_id, target_id, reason, status)
            VALUES ($1, $2, $3, 'pending')
            ON CONFLICT (reporter_id, target_id) DO NOTHING
            """,
            reporter_id,
            target_id,
            reason[:500],
        )
        distinct_count = await conn.fetchval(
            "SELECT COUNT(DISTINCT reporter_id) FROM reports WHERE target_id = $1 AND status = 'pending'",
            target_id,
        )
        if distinct_count >= 3:
            await conn.execute("UPDATE users SET is_active = FALSE WHERE user_id = $1", target_id)
        return int(distinct_count)


async def get_next_pending_verification() -> Optional[Dict[str, Any]]:
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT * FROM users
            WHERE verify_status = 'pending' AND verify_video_file_id IS NOT NULL
            ORDER BY created_at ASC
            LIMIT 1
            """
        )
        return dict(row) if row else None


async def get_next_pending_report() -> Optional[Dict[str, Any]]:
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT r.*, u.name AS target_name, u.age AS target_age, u.gender AS target_gender,
                   u.username AS target_username, u.photo_file_id AS target_photo,
                   u.bio AS target_bio, u.city AS target_city, u.country_code AS target_country,
                   u.is_verified AS target_verified
            FROM reports r
            JOIN users u ON u.user_id = r.target_id
            WHERE r.status = 'pending'
            ORDER BY r.created_at ASC
            LIMIT 1
            """
        )
        return dict(row) if row else None


async def resolve_reports_for_target(target_id: int, status: str = "resolved") -> None:
    async with pool.acquire() as conn:
        await conn.execute("UPDATE reports SET status = $2 WHERE target_id = $1 AND status = 'pending'", target_id, status)


async def apply_ban(user_id: int, duration_seconds: Optional[int], is_perm: bool, reason: str = "") -> Optional[Dict[str, Any]]:
    async with pool.acquire() as conn:
        if is_perm:
            row = await conn.fetchrow(
                """
                UPDATE users
                SET is_perm_banned = TRUE, banned_until = NULL, is_active = FALSE,
                    verify_status = CASE WHEN verify_status = 'pending' THEN 'rejected' ELSE verify_status END,
                    ban_reason = $2
                WHERE user_id = $1
                RETURNING *
                """,
                user_id,
                reason,
            )
        else:
            until = datetime.now(timezone.utc) + timedelta(seconds=duration_seconds or 3600)
            row = await conn.fetchrow(
                """
                UPDATE users
                SET is_perm_banned = FALSE, banned_until = $2, is_active = FALSE,
                    verify_status = CASE WHEN verify_status = 'pending' THEN 'rejected' ELSE verify_status END,
                    ban_reason = $3
                WHERE user_id = $1
                RETURNING *
                """,
                user_id,
                until,
                reason,
            )
        return dict(row) if row else None


async def unban_user(user_id: int) -> Optional[Dict[str, Any]]:
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            UPDATE users
            SET is_perm_banned = FALSE, banned_until = NULL, ban_reason = NULL,
                is_active = CASE WHEN reg_step = 'completed' THEN TRUE ELSE FALSE END
            WHERE user_id = $1
            RETURNING *
            """,
            user_id,
        )
        return dict(row) if row else None


async def grant_vip(user_id: int, days: int = 0, lifetime: bool = False) -> Optional[Dict[str, Any]]:
    async with pool.acquire() as conn:
        if lifetime:
            row = await conn.fetchrow(
                "UPDATE users SET is_lifetime_vip = TRUE WHERE user_id = $1 RETURNING *",
                user_id,
            )
        else:
            cur = await conn.fetchrow("SELECT vip_until FROM users WHERE user_id = $1", user_id)
            if not cur:
                return None
            now = datetime.now(timezone.utc)
            base = cur["vip_until"]
            if base is None or base < now:
                base = now
            new_until = base + timedelta(days=days)
            row = await conn.fetchrow(
                "UPDATE users SET vip_until = $2 WHERE user_id = $1 RETURNING *",
                user_id,
                new_until,
            )
        return dict(row) if row else None


async def revoke_vip_days(user_id: int, days: int, was_lifetime: bool) -> None:
    async with pool.acquire() as conn:
        if was_lifetime:
            await conn.execute("UPDATE users SET is_lifetime_vip = FALSE WHERE user_id = $1", user_id)
        elif days > 0:
            await conn.execute(
                """
                UPDATE users
                SET vip_until = CASE
                    WHEN vip_until IS NULL THEN NULL
                    WHEN vip_until - make_interval(days => $2) < NOW() THEN NULL
                    ELSE vip_until - make_interval(days => $2)
                END
                WHERE user_id = $1
                """,
                user_id,
                days,
            )


async def record_payment(
    user_id: int, charge_id: str, tariff: str, amount: int, days_granted: int
) -> Dict[str, Any]:
    deadline = datetime.now(timezone.utc) + timedelta(hours=48)
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO payments (user_id, telegram_payment_charge_id, tariff, amount, days_granted, refund_deadline, status)
            VALUES ($1, $2, $3, $4, $5, $6, 'paid')
            RETURNING *
            """,
            user_id,
            charge_id,
            tariff,
            amount,
            days_granted,
            deadline,
        )
        return dict(row)


async def get_user_payments(user_id: int) -> List[Dict[str, Any]]:
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT * FROM payments WHERE user_id = $1 ORDER BY created_at DESC LIMIT 20",
            user_id,
        )
        return [dict(r) for r in rows]


async def get_payment_by_id(payment_id: int) -> Optional[Dict[str, Any]]:
    async with pool.acquire() as conn:
        row = await conn.fetchrow("SELECT * FROM payments WHERE id = $1", payment_id)
        return dict(row) if row else None


async def set_payment_status(payment_id: int, status: str) -> Optional[Dict[str, Any]]:
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "UPDATE payments SET status = $2 WHERE id = $1 RETURNING *",
            payment_id,
            status,
        )
        return dict(row) if row else None


async def get_pending_refunds() -> List[Dict[str, Any]]:
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT p.*, u.username, u.name
            FROM payments p
            JOIN users u ON u.user_id = p.user_id
            WHERE p.status = 'pending_refund'
            ORDER BY p.created_at ASC
            LIMIT 30
            """
        )
        return [dict(r) for r in rows]


async def get_moderators() -> List[Dict[str, Any]]:
    async with pool.acquire() as conn:
        rows = await conn.fetch("SELECT user_id, username, name FROM users WHERE role = 'moderator' ORDER BY user_id")
        return [dict(r) for r in rows]


async def get_staff_ids() -> List[int]:
    async with pool.acquire() as conn:
        rows = await conn.fetch("SELECT user_id FROM users WHERE role = 'moderator'")
        ids = {r["user_id"] for r in rows}
        if config.ADMIN_ID:
            ids.add(config.ADMIN_ID)
        return list(ids)


async def get_user_reports_count(user_id: int) -> int:
    async with pool.acquire() as conn:
        return int(await conn.fetchval("SELECT COUNT(*) FROM reports WHERE target_id = $1", user_id) or 0)


async def get_stats() -> Dict[str, Any]:
    async with pool.acquire() as conn:
        total = await conn.fetchval("SELECT COUNT(*) FROM users")
        males = await conn.fetchval("SELECT COUNT(*) FROM users WHERE gender = 'male'")
        females = await conn.fetchval("SELECT COUNT(*) FROM users WHERE gender = 'female'")
        teens = await conn.fetchval("SELECT COUNT(*) FROM users WHERE age BETWEEN 12 AND 17")
        adults = await conn.fetchval("SELECT COUNT(*) FROM users WHERE age BETWEEN 18 AND 35")
        verified = await conn.fetchval("SELECT COUNT(*) FROM users WHERE is_verified = TRUE")
        active = await conn.fetchval("SELECT COUNT(*) FROM users WHERE is_active = TRUE AND is_paused = FALSE AND is_perm_banned = FALSE")
        online_24h = await conn.fetchval("SELECT COUNT(*) FROM users WHERE last_active_at >= NOW() - INTERVAL '24 hours'")
        vips = await conn.fetchval("SELECT COUNT(*) FROM users WHERE is_lifetime_vip = TRUE OR vip_until > NOW()")
        ref_links = await conn.fetchval("SELECT COUNT(*) FROM users WHERE ref_code IS NOT NULL")
        ref_invited = await conn.fetchval("SELECT COALESCE(SUM(ref_count_valid), 0) FROM users")
        stars_earned = await conn.fetchval("SELECT COALESCE(SUM(amount), 0) FROM payments WHERE status != 'refunded'")
        pending_verify = await conn.fetchval("SELECT COUNT(*) FROM users WHERE verify_status = 'pending'")
        pending_reports = await conn.fetchval("SELECT COUNT(*) FROM reports WHERE status = 'pending'")
        lang_rows = await conn.fetch("SELECT lang, COUNT(*) AS cnt FROM users GROUP BY lang")
        by_lang = {r["lang"]: r["cnt"] for r in lang_rows}
        return {
            "total": total,
            "males": males,
            "females": females,
            "teens": teens,
            "adults": adults,
            "verified": verified,
            "active": active,
            "online_24h": online_24h,
            "vips": vips,
            "ref_links": ref_links,
            "ref_invited": ref_invited,
            "stars_earned": stars_earned,
            "pending_verify": pending_verify,
            "pending_reports": pending_reports,
            "by_lang": by_lang,
        }


async def generate_txt_report() -> str:
    stats = await get_stats()
    async with pool.acquire() as conn:
        referrers = await conn.fetch(
            """
            SELECT user_id, username, name, ref_code, ref_count_valid
            FROM users
            WHERE ref_count_valid > 0
            ORDER BY ref_count_valid DESC
            LIMIT 200
            """
        )
        users_rows = await conn.fetch(
            """
            SELECT user_id, username, name, gender, age, lang, country_code, is_verified,
                   (is_lifetime_vip = TRUE OR vip_until > NOW()) AS is_vip
            FROM users
            ORDER BY created_at DESC
            LIMIT 1000
            """
        )
    lines = [
        "=== ОТЧЁТ БОТА ЗНАКОМСТВ ===",
        f"Дата: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        f"Всего пользователей: {stats['total']}",
        f"Мужчины: {stats['males']} | Девушки: {stats['females']}",
        f"Возраст 12-17: {stats['teens']} | 18-35: {stats['adults']}",
        f"Верифицированы (☑️): {stats['verified']} | Активные: {stats['active']}",
        f"Онлайн 24ч: {stats['online_24h']} | VIP: {stats['vips']}",
        f"Заработано Stars: {stats['stars_earned']} ⭐",
        f"По языкам: {stats['by_lang']}",
        "",
        "=== ТОП РЕФЕРЕРОВ ===",
    ]
    for r in referrers:
        uname = f"@{r['username']}" if r["username"] else "no_username"
        lines.append(f"ID={r['user_id']} | {uname} | code={r['ref_code']} | valid_refs={r['ref_count_valid']}")
    lines.append("")
    lines.append("=== СПИСОК ПОЛЬЗОВАТЕЛЕЙ (до 1000 последних) ===")
    for u in users_rows:
        uname = f"@{u['username']}" if u["username"] else "no_username"
        g = "М" if u["gender"] == "male" else ("Ж" if u["gender"] == "female" else "-")
        v = "☑️" if u["is_verified"] else "-"
        vip = "VIP" if u["is_vip"] else "FREE"
        lines.append(f"{u['user_id']} | {uname} | {g} | {u['age'] or '-'} | {u['lang']}/{u['country_code'] or '-'} | {v} | {vip}")
    return "\n".join(lines)


async def get_broadcast_recipients(audience: str) -> List[int]:
    async with pool.acquire() as conn:
        if audience == "all":
            rows = await conn.fetch("SELECT user_id FROM users WHERE is_perm_banned = FALSE")
        elif audience == "male":
            rows = await conn.fetch("SELECT user_id FROM users WHERE gender = 'male' AND is_perm_banned = FALSE")
        elif audience == "female":
            rows = await conn.fetch("SELECT user_id FROM users WHERE gender = 'female' AND is_perm_banned = FALSE")
        else:
            rows = await conn.fetch("SELECT user_id FROM users WHERE lang = $1 AND is_perm_banned = FALSE", audience)
        return [r["user_id"] for r in rows]


async def get_inactive_users_for_nudge() -> List[Dict[str, Any]]:
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT user_id, lang
            FROM users
            WHERE is_active = TRUE
              AND is_paused = FALSE
              AND is_perm_banned = FALSE
              AND (banned_until IS NULL OR banned_until < NOW())
              AND last_active_at < NOW() - INTERVAL '72 hours'
              AND reminder_sent = FALSE
            LIMIT 200
            """
        )
        return [dict(r) for r in rows]


async def mark_reminder_sent(user_id: int) -> None:
    async with pool.acquire() as conn:
        await conn.execute("UPDATE users SET reminder_sent = TRUE WHERE user_id = $1", user_id)
