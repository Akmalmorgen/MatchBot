import asyncio
import html
import logging
from typing import Optional, Tuple
from aiogram import Bot
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramRetryAfter,
)
from aiogram.types import InlineKeyboardMarkup, ReplyKeyboardMarkup

import config
import db

logger = logging.getLogger(__name__)


async def safe_send_message(
    bot: Bot,
    chat_id: int,
    text: str,
    *,
    parse_mode: Optional[str] = "HTML",
    reply_markup: Optional[InlineKeyboardMarkup | ReplyKeyboardMarkup] = None,
    context: str = "",
) -> Tuple[bool, Optional[str]]:
    ctx = f" [{context}]" if context else ""
    for attempt in range(2):
        try:
            await bot.send_message(
                chat_id=chat_id,
                text=text,
                parse_mode=parse_mode,
                reply_markup=reply_markup,
            )
            return True, None
        except TelegramForbiddenError as e:
            logger.warning("TelegramForbiddenError sending message to %s%s: %s", chat_id, ctx, e)
            return False, "forbidden"
        except TelegramRetryAfter as e:
            delay = min(float(e.retry_after) + 0.5, 30.0)
            if attempt == 0:
                logger.warning("TelegramRetryAfter (%ss) sending message to %s%s; retrying", delay, chat_id, ctx)
                await asyncio.sleep(delay)
                continue
            logger.warning("TelegramRetryAfter exhausted sending message to %s%s: %s", chat_id, ctx, e)
            return False, "retry_after"
        except TelegramBadRequest as e:
            logger.error(
                "TelegramBadRequest sending message to %s%s: %s | text_preview=%r",
                chat_id,
                ctx,
                e,
                text[:160],
            )
            return False, "bad_request"
        except TelegramAPIError as e:
            logger.error("TelegramAPIError sending message to %s%s: %s", chat_id, ctx, e)
            return False, "api_error"
        except Exception:
            logger.exception("Unexpected error sending message to %s%s", chat_id, ctx)
            return False, "error"
    return False, "error"


async def safe_send_voice(
    bot: Bot,
    chat_id: int,
    voice_file_id: str,
    *,
    caption: Optional[str] = None,
    parse_mode: Optional[str] = "HTML",
    context: str = "",
) -> Tuple[bool, Optional[str]]:
    ctx = f" [{context}]" if context else ""
    try:
        await bot.send_voice(chat_id=chat_id, voice=voice_file_id, caption=caption, parse_mode=parse_mode)
        return True, None
    except TelegramForbiddenError as e:
        logger.warning("TelegramForbiddenError sending voice to %s%s: %s", chat_id, ctx, e)
        return False, "forbidden"
    except TelegramBadRequest as e:
        logger.error("TelegramBadRequest sending voice to %s%s: %s", chat_id, ctx, e)
        return False, "bad_request"
    except Exception:
        logger.exception("Unexpected error sending voice to %s%s", chat_id, ctx)
        return False, "error"


async def safe_send_video_note(
    bot: Bot,
    chat_id: int,
    video_note_file_id: str,
    *,
    context: str = "",
) -> Tuple[bool, Optional[str]]:
    ctx = f" [{context}]" if context else ""
    try:
        await bot.send_video_note(chat_id=chat_id, video_note=video_note_file_id)
        return True, None
    except TelegramForbiddenError as e:
        logger.warning("TelegramForbiddenError sending video_note to %s%s: %s", chat_id, ctx, e)
        return False, "forbidden"
    except TelegramBadRequest as e:
        logger.error("TelegramBadRequest sending video_note to %s%s: %s", chat_id, ctx, e)
        return False, "bad_request"
    except Exception:
        logger.exception("Unexpected error sending video_note to %s%s", chat_id, ctx)
        return False, "error"


async def safe_send_audio(
    bot: Bot,
    chat_id: int,
    audio_file_id: str,
    *,
    caption: Optional[str] = None,
    parse_mode: Optional[str] = "HTML",
    context: str = "",
) -> Tuple[bool, Optional[str]]:
    ctx = f" [{context}]" if context else ""
    try:
        await bot.send_audio(chat_id=chat_id, audio=audio_file_id, caption=caption, parse_mode=parse_mode)
        return True, None
    except TelegramForbiddenError as e:
        logger.warning("TelegramForbiddenError sending audio to %s%s: %s", chat_id, ctx, e)
        return False, "forbidden"
    except TelegramBadRequest as e:
        logger.error("TelegramBadRequest sending audio to %s%s: %s", chat_id, ctx, e)
        return False, "bad_request"
    except Exception:
        logger.exception("Unexpected error sending audio to %s%s", chat_id, ctx)
        return False, "error"


async def safe_copy_message(
    bot: Bot,
    target_chat_id: int,
    from_chat_id: int,
    message_id: int,
    *,
    context: str = "broadcast",
) -> Tuple[bool, Optional[str]]:
    ctx = f" [{context}]" if context else ""
    for attempt in range(2):
        try:
            await bot.copy_message(chat_id=target_chat_id, from_chat_id=from_chat_id, message_id=message_id)
            return True, None
        except TelegramForbiddenError as e:
            logger.warning("TelegramForbiddenError copying message to %s%s: %s", target_chat_id, ctx, e)
            return False, "forbidden"
        except TelegramRetryAfter as e:
            delay = min(float(e.retry_after) + 0.5, 30.0)
            if attempt == 0:
                logger.warning("TelegramRetryAfter (%ss) copying message to %s%s; retrying", delay, target_chat_id, ctx)
                await asyncio.sleep(delay)
                continue
            return False, "retry_after"
        except TelegramBadRequest as e:
            logger.error("TelegramBadRequest copying message to %s%s: %s", target_chat_id, ctx, e)
            return False, "bad_request"
        except TelegramAPIError as e:
            logger.error("TelegramAPIError copying message to %s%s: %s", target_chat_id, ctx, e)
            return False, "api_error"
        except Exception:
            logger.exception("Unexpected error copying message to %s%s", target_chat_id, ctx)
            return False, "error"
    return False, "error"


async def notify_admin(
    bot: Bot,
    text: str,
    *,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
    context: str = "admin_notify",
) -> bool:
    if not config.ADMIN_ID:
        logger.warning("ADMIN_ID is not configured; skipped %s", context)
        return False
    ok, _ = await safe_send_message(bot, config.ADMIN_ID, text, reply_markup=reply_markup, context=context)
    return ok


async def notify_staff(
    bot: Bot,
    text: str,
    *,
    exclude_user_id: Optional[int] = None,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
    context: str = "staff_notify",
) -> int:
    staff_ids = await db.get_staff_ids(exclude_user_id=exclude_user_id)
    delivered = 0
    for sid in staff_ids:
        ok, _ = await safe_send_message(bot, sid, text, reply_markup=reply_markup, context=context)
        if ok:
            delivered += 1
        await asyncio.sleep(0.03)
    return delivered


async def notify_new_report(
    bot: Bot,
    report_id: int,
    reporter_id: int,
    reported_id: int,
    reason: str,
) -> bool:
    claimed = await db.claim_report_notification(report_id)
    if not claimed:
        return False
    text = (
        f"🚨 <b>Новая жалоба #{report_id}</b>\n"
        f"На пользователя: <code>{reported_id}</code>\n"
        f"От пользователя: <code>{reporter_id}</code>\n"
        f"Причина: <b>{html.escape((reason or '—')[:300])}</b>\n\n"
        f"Откройте раздел «🚨 Жалобы» в панели управления."
    )
    sent = await notify_staff(bot, text, exclude_user_id=reporter_id, context=f"report:{report_id}")
    return sent > 0


async def notify_refund_request(
    bot: Bot,
    payment_id: int,
    user_id: int,
    amount: int,
    tariff: str,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
) -> bool:
    claimed = await db.claim_payment_refund_notification(payment_id)
    if not claimed:
        return False
    text = (
        f"💸 <b>Запрос возврата Stars</b>\n"
        f"Платёж: <code>#{payment_id}</code>\n"
        f"Пользователь: <code>{user_id}</code>\n"
        f"Тариф: <b>{html.escape(str(tariff))}</b> — <b>{amount} ⭐</b>"
    )
    return await notify_admin(bot, text, reply_markup=reply_markup, context=f"refund_req:{payment_id}")


async def notify_verify_submitted(
    bot: Bot,
    request_id: int,
    user_id: int,
    name: Optional[str],
    age: Optional[int],
    gender: Optional[str],
    username: Optional[str],
) -> bool:
    claimed = await db.claim_verify_notification(request_id)
    if not claimed:
        return False
    uname_safe = html.escape(username or "-")
    name_safe = html.escape(name or "-")
    text = (
        f"🎥 <b>Новый кружок на проверке (#{request_id})</b>\n"
        f"ID: <code>{user_id}</code> (@{uname_safe})\n"
        f"Анкета: <b>{name_safe}</b>, {age or '?'} | пол: <b>{html.escape(gender or '-')}</b>\n\n"
        f"Откройте раздел «🎥 Проверка анкет» в панели управления."
    )
    sent = await notify_staff(bot, text, exclude_user_id=user_id, context=f"verify_req:{request_id}")
    return sent > 0
