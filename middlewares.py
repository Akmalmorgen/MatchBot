from collections import deque
from datetime import datetime, timezone
import time
from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Message, CallbackQuery

import config
import db
from locales import t, match_btn
from keyboards import check_username_kb, human_check_kb
from notifications import safe_send_message

_start_timestamps: deque = deque()
_raid_alert_sent_at: float = 0.0
_human_verified_cache: set = set()


def format_ban_remaining(user: Any, lang: str) -> str:
    if db.rec_get(user, "is_perm_banned"):
        return t(lang, "perm_banned")
    until = db.rec_get(user, "banned_until")
    if not until:
        return t(lang, "perm_banned")
    if until.tzinfo is None:
        until = until.replace(tzinfo=timezone.utc)
    delta = until - datetime.now(timezone.utc)
    total_sec = max(0, int(delta.total_seconds()))
    days, rem = divmod(total_sec, 86400)
    hours, rem = divmod(rem, 3600)
    mins = rem // 60
    parts = []
    if days:
        parts.append(f"{days}д")
    if hours:
        parts.append(f"{hours}ч")
    if mins or not parts:
        parts.append(f"{mins}м")
    return " ".join(parts)


class UserSyncAndGuardMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        from_user = getattr(event, "from_user", None)
        if not from_user or from_user.is_bot:
            return await handler(event, data)

        user_id = from_user.id
        username = from_user.username

        # Анти-рейд защита от массовых запусков бота
        if isinstance(event, Message) and event.text and event.text.startswith("/start"):
            global _raid_alert_sent_at
            now_ts = time.monotonic()
            while _start_timestamps and now_ts - _start_timestamps[0][0] > config.ANTI_RAID_WINDOW_SEC:
                _start_timestamps.popleft()

            existing = await db.get_user(user_id)
            if not existing and not any(start_user_id == user_id for _, start_user_id in _start_timestamps):
                _start_timestamps.append((now_ts, user_id))

            if not existing and len(_start_timestamps) > config.ANTI_RAID_THRESHOLD and user_id not in _human_verified_cache:
                bot = data.get("bot")
                if bot and config.ADMIN_ID and now_ts - _raid_alert_sent_at > 120:
                    _raid_alert_sent_at = now_ts
                    await safe_send_message(
                        bot,
                        config.ADMIN_ID,
                        f"🛡 Anti-Raid: зафиксировано {len(_start_timestamps)} новых запусков бота за {config.ANTI_RAID_WINDOW_SEC}с!",
                        context="anti_raid_alert",
                    )
                await event.answer(t("ru", "anti_raid_prompt"), reply_markup=human_check_kb("ru"))
                return

        # Разрешаем нажатие кнопки «Я человек» до записи в БД
        if isinstance(event, Message) and match_btn(event.text or "", "btn_im_human"):
            _human_verified_cache.add(user_id)

        user = await db.sync_username_and_activity(user_id, username)
        if user:
            data["db_user"] = user
            lang = db.rec_get(user, "lang") or "ru"

            # Проверка активной блокировки (учитывает истечение banned_until)
            if user_id != config.ADMIN_ID and db.is_user_banned(user):
                until_str = format_ban_remaining(user, lang)
                reason = db.rec_get(user, "ban_reason") or "—"
                if isinstance(event, Message):
                    await event.answer(t(lang, "banned_msg", until=until_str, reason=reason))
                elif isinstance(event, CallbackQuery):
                    await event.answer(t(lang, "banned_msg", until=until_str, reason=reason), show_alert=True)
                return

            # Проверка @username только при нажатии кнопок ленты / симпатий (без ложных срабатываний на ввод текста)
            if isinstance(event, Message) and db.rec_get(user, "reg_step") == "completed" and not username:
                txt = (event.text or "").strip()
                if any(
                    match_btn(txt, key)
                    for key in ("btn_m1", "btn_m3", "btn_like", "btn_superlike", "btn_dislike")
                ):
                    await event.answer(t(lang, "username_missing"), reply_markup=check_username_kb(lang))
                    return

        return await handler(event, data)
