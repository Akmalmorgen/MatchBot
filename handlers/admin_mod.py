import asyncio
import html
import logging
from datetime import datetime, timezone
from aiogram import Router, F, Bot
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import Message, CallbackQuery, BufferedInputFile

import config
import db
from locales import match_btn, t
import keyboards as kb
from notifications import safe_send_message, safe_copy_message

logger = logging.getLogger(__name__)
router = Router()


class AdminModFSM(StatesGroup):
    lookup_user = State()
    ban_target = State()
    ban_duration = State()
    ban_reason = State()
    unban_target = State()
    verify_review = State()
    report_review = State()
    add_mod = State()
    del_mod = State()
    grant_vip_target = State()
    grant_vip_days = State()
    reset_ref_target = State()
    broadcast_audience = State()
    broadcast_content = State()
    search_payments = State()
    refund_id = State()


def is_admin(user) -> bool:
    return bool(user and config.ADMIN_ID and db.rec_get(user, "user_id") == config.ADMIN_ID)


def is_staff(user) -> bool:
    return bool(
        user
        and (
            (config.ADMIN_ID and db.rec_get(user, "user_id") == config.ADMIN_ID)
            or db.rec_get(user, "role") == "moderator"
        )
    )


def staff_menu_kb(user_id: int):
    return kb.admin_panel_kb() if config.ADMIN_ID and user_id == config.ADMIN_ID else kb.mod_panel_kb()


@router.message(
    F.func(
        lambda m: m.text
        and any(match_btn(m.text, key) for key in ("btn_stop_feed", "btn_back", "btn_cancel"))
    )
)
async def staff_back_or_cancel(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    cur = await state.get_state() or ""
    lang = db.rec_get(user, "lang") or "ru"
    is_menu = match_btn(message.text or "", "btn_stop_feed")

    if cur.startswith("FeedFSM:"):
        if is_menu:
            await state.clear()
            return await message.answer(
                t(lang, "main_menu_title"),
                reply_markup=kb.main_menu_kb(lang, user["user_id"], user["role"]),
            )
        from handlers.user import show_current_or_next_feed_card
        return await show_current_or_next_feed_card(message, state, user)

    if cur.startswith("EditProfileFSM:"):
        from handlers.user import open_my_profile
        await state.clear()
        if is_menu:
            return await message.answer(
                t(lang, "main_menu_title"),
                reply_markup=kb.main_menu_kb(lang, user["user_id"], user["role"]),
            )
        return await open_my_profile(message, state)

    await state.clear()
    if is_menu:
        await message.answer(
            t(lang, "main_menu_title"),
            reply_markup=kb.main_menu_kb(lang, user["user_id"], user["role"]),
        )
    elif is_staff(user) and (cur.startswith("AdminModFSM:") or match_btn(message.text or "", "btn_back")):
        await message.answer("Панель управления:", reply_markup=staff_menu_kb(user["user_id"]))
    else:
        await message.answer(
            t(lang, "main_menu_title"),
            reply_markup=kb.main_menu_kb(lang, user["user_id"], user["role"]),
        )


@router.message(F.func(lambda m: m.text and (match_btn(m.text, "btn_admin") or match_btn(m.text, "btn_mod"))))
async def open_staff_panel(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not is_staff(user):
        return
    await state.clear()
    await message.answer("Панель управления:", reply_markup=staff_menu_kb(user["user_id"]))


# --- Статистика и выгрузка .txt ---
@router.message(F.text == "📊 Статистика")
async def admin_stats(message: Message) -> None:
    user = await db.get_user(message.from_user.id)
    if not is_admin(user):
        return
    total = await db.pool.fetchval("SELECT COUNT(*) FROM users")
    completed = await db.pool.fetchval("SELECT COUNT(*) FROM users WHERE reg_step = 'completed'")
    active = await db.pool.fetchval("SELECT COUNT(*) FROM users WHERE is_active = TRUE AND is_banned = FALSE")
    banned = await db.pool.fetchval("SELECT COUNT(*) FROM users WHERE is_banned = TRUE")
    vips = await db.pool.fetchval("SELECT COUNT(*) FROM users WHERE is_lifetime_vip = TRUE OR vip_until > NOW()")
    ver_pending = await db.count_pending_verifications()
    ver_drafts = await db.pool.fetchval("SELECT COUNT(*) FROM verification_requests WHERE status = 'draft'")
    rep_pending = await db.pool.fetchval("SELECT COUNT(*) FROM reports WHERE status = 'pending'")
    ref_pending = await db.pool.fetchval(
        "SELECT COUNT(*) FROM payments WHERE status IN ('pending_refund', 'refund_requested')"
    )
    stars_sum = await db.pool.fetchval("SELECT COALESCE(SUM(amount), 0) FROM payments WHERE status = 'paid'")

    text = (
        f"📊 <b>Статистика бота:</b>\n\n"
        f"👥 Всего в базе: <b>{total}</b>\n"
        f"✅ Завершили анкету: <b>{completed}</b>\n"
        f"🔥 Активных в ленте: <b>{active}</b>\n"
        f"🚫 В бане: <b>{banned}</b>\n"
        f"👑 Активных VIP: <b>{vips}</b>\n"
        f"🎥 Кружки в очереди (pending): <b>{ver_pending}</b> (черновиков: {ver_drafts})\n"
        f"🚨 Открытых жалоб: <b>{rep_pending}</b>\n"
        f"⏳ Запросов возврата: <b>{ref_pending}</b>\n"
        f"⭐ Доход Stars (оплачено): <b>{stars_sum}</b>"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=kb.admin_panel_kb())


@router.message(F.text == "📄 Выгрузить .txt отчёт")
async def admin_export_txt(message: Message) -> None:
    user = await db.get_user(message.from_user.id)
    if not is_admin(user):
        return
    rows = await db.pool.fetch(
        "SELECT user_id, username, name, age, gender, country_code, city, is_verified, is_banned, referrals_count FROM users ORDER BY created_at DESC LIMIT 5000"
    )
    lines = ["ID | Username | Name | Age | Gender | Country | City | Verified | Banned | Refs"]
    for r in rows:
        lines.append(
            f"{r['user_id']} | @{r['username'] or '-'} | {r['name'] or '-'} | {r['age'] or '-'} | "
            f"{r['gender'] or '-'} | {r['country_code'] or '-'} | {r['city'] or '-'} | "
            f"{r['is_verified']} | {r['is_banned']} | {r['referrals_count']}"
        )
    data = "\n".join(lines).encode("utf-8")
    doc = BufferedInputFile(data, filename="users_report.txt")
    await message.answer_document(doc, caption=f"📄 Выгружено записей: {len(rows)}")


# --- Проверка видео-верификации (только актуальные pending из verification_requests) ---
async def send_next_verify(message: Message, state: FSMContext, staff_user) -> None:
    req = await db.get_next_pending_verify()
    if not req:
        await state.clear()
        return await message.answer("✅ Очередь проверки кружков пуста!", reply_markup=staff_menu_kb(staff_user["user_id"]))

    await state.set_state(AdminModFSM.verify_review)
    await state.update_data(verify_request_id=req["request_id"], verify_target_id=req["user_id"])
    caption = (
        f"🎥 <b>Проверка кружка #{req['request_id']}</b>\n"
        f"ID: <code>{req['user_id']}</code> (@{html.escape(req['username'] or '-')})\n"
        f"Имя: <b>{html.escape(req['name'] or '-')}</b>, {req['age'] or '?'} лет, пол: <b>{html.escape(req['gender'] or '-')}</b>"
    )
    if req["photo_id"]:
        await message.answer_photo(req["photo_id"], caption=caption, parse_mode="HTML")
    else:
        await message.answer(caption, parse_mode="HTML")
    await message.answer_video_note(req["video_note_file_id"], reply_markup=kb.verify_action_kb())


@router.message(F.text.in_({"🎥 Проверка анкет", "🎥 Кружки"}))
async def start_verify_queue(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not is_staff(user):
        return
    await send_next_verify(message, state, user)


@router.message(AdminModFSM.verify_review)
async def process_verify_review(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not is_staff(user):
        await state.clear()
        return
    data = await state.get_data()
    req_id = data.get("verify_request_id")
    tid = data.get("verify_target_id")
    if not req_id or not tid:
        await state.clear()
        return await message.answer("Панель управления:", reply_markup=staff_menu_kb(user["user_id"]))

    txt = (message.text or "").strip()

    if txt in ("✅ Одобрить", "✅ Пропустить"):
        resolved = await db.resolve_verify_request(req_id, "approved", user["user_id"])
        if not resolved:
            await message.answer("ℹ️ Эта заявка уже обработана или заменена новым кружком.")
            return await send_next_verify(message, state, user)
        target = await db.get_user(tid)
        t_lang = db.rec_get(target, "lang") or "ru"
        await safe_send_message(
            message.bot,
            tid,
            t(t_lang, "verify_approved_msg"),
            context=f"verify_approve:{req_id}",
        )
        await message.answer(f"✅ Заявка #{req_id} одобрена.")
        return await send_next_verify(message, state, user)

    if txt == "❌ Отклонить":
        resolved = await db.resolve_verify_request(req_id, "rejected", user["user_id"], note="Отклонено модератором")
        if not resolved:
            await message.answer("ℹ️ Эта заявка уже обработана или заменена новым кружком.")
            return await send_next_verify(message, state, user)
        target = await db.get_user(tid)
        t_lang = db.rec_get(target, "lang") or "ru"
        await safe_send_message(
            message.bot,
            tid,
            t(t_lang, "verify_rejected_msg"),
            context=f"verify_reject:{req_id}",
        )
        await message.answer(f"❌ Заявка #{req_id} отклонена (пользователю предложено переснять кружок).")
        return await send_next_verify(message, state, user)

    if txt == "🔨 Бан":
        resolved = await db.resolve_verify_request(req_id, "rejected", user["user_id"], note="Бан при видео-верификации")
        if not resolved:
            await message.answer("ℹ️ Эта заявка уже обработана или заменена новым кружком.")
            return await send_next_verify(message, state, user)
        await db.update_user(
            tid,
            is_banned=True,
            is_active=False,
            banned_until=None,
            ban_reason="Не пройдена видео-верификация",
        )
        target = await db.get_user(tid)
        t_lang = db.rec_get(target, "lang") or "ru"
        await safe_send_message(
            message.bot,
            tid,
            t(t_lang, "verify_banned_msg"),
            context=f"verify_ban:{req_id}",
        )
        await message.answer("🔨 Пользователь забанен, заявка закрыта.")
        return await send_next_verify(message, state, user)

    await message.answer("Выберите действие на клавиатуре:", reply_markup=kb.verify_action_kb())


# --- Жалобы ---
async def send_next_report(message: Message, state: FSMContext, staff_user) -> None:
    rep = await db.pool.fetchrow(
        "SELECT * FROM reports WHERE status = 'pending' ORDER BY created_at ASC, id ASC LIMIT 1"
    )
    if not rep:
        await state.clear()
        return await message.answer("✅ Новых жалоб нет!", reply_markup=staff_menu_kb(staff_user["user_id"]))

    target = await db.get_user(rep["reported_id"])
    await state.set_state(AdminModFSM.report_review)
    await state.update_data(report_id=rep["id"], reported_user_id=rep["reported_id"])

    info = (
        f"🚨 <b>Жалоба #{rep['id']}</b>\n"
        f"На кого: <code>{rep['reported_id']}</code> (@{html.escape(db.rec_get(target, 'username') or '-')})\n"
        f"От кого: <code>{rep['reporter_id']}</code>\n"
        f"Причина: <b>{html.escape(rep['reason'] or '-')}</b>"
    )
    if target and db.rec_get(target, "photo_id"):
        await message.answer_photo(target["photo_id"], caption=info, parse_mode="HTML", reply_markup=kb.report_action_kb())
    else:
        await message.answer(info, parse_mode="HTML", reply_markup=kb.report_action_kb())


@router.message(F.text.in_({"🚨 Жалобы", "🚨 Следующая жалоба"}))
async def start_reports_queue(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not is_staff(user):
        return
    await send_next_report(message, state, user)


@router.message(AdminModFSM.report_review)
async def process_report_review(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not is_staff(user):
        await state.clear()
        return
    data = await state.get_data()
    rep_id = data.get("report_id")
    tid = data.get("reported_user_id")
    if not rep_id or not tid:
        await state.clear()
        return await message.answer("Панель управления:", reply_markup=staff_menu_kb(user["user_id"]))

    if message.text == "🔨 Бан":
        await db.pool.execute("UPDATE reports SET status = 'resolved' WHERE reported_id = $1 AND status = 'pending'", tid)
        await db.update_user(tid, is_banned=True, is_active=False, banned_until=None, ban_reason="Нарушение правил по жалобе")
        target = await db.get_user(tid)
        t_lang = db.rec_get(target, "lang") or "ru"
        await safe_send_message(message.bot, tid, t(t_lang, "report_ban_notify"), context=f"report_ban:{rep_id}")
        await message.answer("🔨 Анкета забанена, все открытые жалобы на неё закрыты.")
        return await send_next_report(message, state, user)

    if message.text == "🙈 Скрыть анкету":
        await db.pool.execute("UPDATE reports SET status = 'resolved' WHERE id = $1", rep_id)
        await db.update_user(tid, is_active=False)
        await message.answer("🙈 Анкета снята с показа (на паузе).")
        return await send_next_report(message, state, user)

    if message.text == "✅ Пропустить":
        await db.pool.execute("UPDATE reports SET status = 'resolved' WHERE id = $1", rep_id)
        await message.answer("✅ Жалоба отклонена.")
        return await send_next_report(message, state, user)

    await message.answer("Выберите действие на клавиатуре:", reply_markup=kb.report_action_kb())


# --- Пробить анкету / Бан / Разбан ---
@router.message(F.text == "🔍 Пробить анкету")
async def ask_lookup_user(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not is_staff(user):
        return
    await state.set_state(AdminModFSM.lookup_user)
    await message.answer("Введите ID или @username пользователя:", reply_markup=kb.cancel_kb("ru"))


@router.message(AdminModFSM.lookup_user)
async def do_lookup_user(message: Message, state: FSMContext) -> None:
    staff = await db.get_user(message.from_user.id)
    if not is_staff(staff):
        await state.clear()
        return
    target = await db.find_user_by_query(message.text or "")
    await state.clear()
    if not target:
        return await message.answer("❌ Пользователь не найден.", reply_markup=staff_menu_kb(staff["user_id"]))

    vip_str = "Навсегда" if db.rec_get(target, "is_lifetime_vip") else (
        str(target["vip_until"]) if db.rec_get(target, "vip_until") else "Нет"
    )
    txt = (
        f"🔍 <b>Досье:</b>\n"
        f"ID: <code>{target['user_id']}</code> | @{html.escape(db.rec_get(target, 'username') or '-')}\n"
        f"Роль: <b>{target['role']}</b> | Шаг: <b>{target['reg_step']}</b>\n"
        f"Имя: <b>{html.escape(db.rec_get(target, 'name') or '-')}</b>, {target['age']}, пол: {target['gender']}\n"
        f"Локация: {db.rec_get(target, 'country_code') or '-'} / {html.escape(db.rec_get(target, 'city') or '-')}\n"
        f"Активна: {target['is_active']} | Вериф: {target['is_verified']} ({db.rec_get(target, 'verify_status') or 'none'}) | Бан: {db.is_user_banned(target)}\n"
        f"VIP: {vip_str} | Рефералов: {target['referrals_count']} (наград: {db.rec_get(target, 'referral_rewards_given') or 0})\n"
        f"О себе: {html.escape(db.rec_get(target, 'bio') or '-')}"
    )
    if db.rec_get(target, "photo_id"):
        await message.answer_photo(target["photo_id"], caption=txt, parse_mode="HTML", reply_markup=staff_menu_kb(staff["user_id"]))
    else:
        await message.answer(txt, parse_mode="HTML", reply_markup=staff_menu_kb(staff["user_id"]))


@router.message(F.text == "🔨 Забанить")
async def ask_ban_target(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not is_staff(user):
        return
    await state.set_state(AdminModFSM.ban_target)
    await message.answer("Введите ID или @username для бана:", reply_markup=kb.cancel_kb("ru"))


@router.message(AdminModFSM.ban_target)
async def ask_ban_duration(message: Message, state: FSMContext) -> None:
    if not is_staff(await db.get_user(message.from_user.id)):
        await state.clear()
        return
    target = await db.find_user_by_query(message.text or "")
    if not target:
        return await message.answer("❌ Пользователь не найден. Попробуйте снова:", reply_markup=kb.cancel_kb("ru"))
    await state.update_data(ban_uid=target["user_id"])
    await state.set_state(AdminModFSM.ban_duration)
    await message.answer("Укажите срок (например: <code>1 час</code>, <code>7 дней</code>, <code>навсегда</code>):", parse_mode="HTML")


@router.message(AdminModFSM.ban_duration)
async def ask_ban_reason(message: Message, state: FSMContext) -> None:
    if not is_staff(await db.get_user(message.from_user.id)):
        await state.clear()
        return
    try:
        delta = db.parse_ban_duration(message.text or "")
    except ValueError:
        return await message.answer(
            "Введите срок текстом: например, <code>10 дней</code>, <code>2 часа</code> или <code>навсегда</code>.",
            parse_mode="HTML",
        )
    until_iso = (datetime.now(timezone.utc) + delta).isoformat() if delta else None
    await state.update_data(ban_until=until_iso)
    await state.set_state(AdminModFSM.ban_reason)
    await message.answer("Укажите причину бана:")


@router.message(AdminModFSM.ban_reason)
async def finish_ban(message: Message, state: FSMContext) -> None:
    staff = await db.get_user(message.from_user.id)
    if not is_staff(staff):
        await state.clear()
        return
    data = await state.get_data()
    uid = data["ban_uid"]
    until_dt = datetime.fromisoformat(data["ban_until"]) if data.get("ban_until") else None
    reason = (message.text or "Нарушение правил").strip()[:250]
    await db.update_user(uid, is_banned=True, is_active=False, banned_until=until_dt, ban_reason=reason)
    await state.clear()
    target = await db.get_user(uid)
    t_lang = db.rec_get(target, "lang") or "ru"
    until_str = until_dt.strftime("%d.%m.%Y %H:%M UTC") if until_dt else t(t_lang, "perm_banned")
    await safe_send_message(
        message.bot,
        uid,
        t(t_lang, "banned_msg", until=until_str, reason=html.escape(reason)),
        context="finish_ban",
    )
    await message.answer(f"🔨 Пользователь <code>{uid}</code> заблокирован.", parse_mode="HTML", reply_markup=staff_menu_kb(staff["user_id"]))


@router.message(F.text == "🕊 Разбанить")
async def ask_unban_target(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not is_staff(user):
        return
    await state.set_state(AdminModFSM.unban_target)
    await message.answer("Введите ID или @username для разбана:", reply_markup=kb.cancel_kb("ru"))


@router.message(AdminModFSM.unban_target)
async def finish_unban(message: Message, state: FSMContext) -> None:
    staff = await db.get_user(message.from_user.id)
    if not is_staff(staff):
        await state.clear()
        return
    target = await db.find_user_by_query(message.text or "")
    await state.clear()
    if not target:
        return await message.answer("❌ Пользователь не найден.", reply_markup=staff_menu_kb(staff["user_id"]))
    is_completed = db.rec_get(target, "reg_step") == "completed"
    await db.update_user(
        target["user_id"],
        is_banned=False,
        banned_until=None,
        ban_reason=None,
        is_active=is_completed,
    )
    await message.answer(f"🕊 Пользователь <code>{target['user_id']}</code> разбанен.", parse_mode="HTML", reply_markup=staff_menu_kb(staff["user_id"]))


# --- Модераторы (только Админ) ---
@router.message(F.text == "🛡 Модераторы")
async def mods_menu(message: Message) -> None:
    user = await db.get_user(message.from_user.id)
    if not is_admin(user):
        return
    await message.answer("Управление модераторами:", reply_markup=kb.mods_submenu_kb())


@router.message(F.text == "➕ Назначить модератора")
async def ask_add_mod(message: Message, state: FSMContext) -> None:
    if not is_admin(await db.get_user(message.from_user.id)):
        return
    await state.set_state(AdminModFSM.add_mod)
    await message.answer("Введите ID или @username нового модератора:", reply_markup=kb.cancel_kb("ru"))


@router.message(AdminModFSM.add_mod)
async def finish_add_mod(message: Message, state: FSMContext) -> None:
    if not is_admin(await db.get_user(message.from_user.id)):
        await state.clear()
        return
    target = await db.find_user_by_query(message.text or "")
    await state.clear()
    if not target:
        return await message.answer("❌ Пользователь не найден.", reply_markup=kb.mods_submenu_kb())
    await db.update_user(target["user_id"], role="moderator")
    await message.answer(f"✅ <code>{target['user_id']}</code> назначен модератором.", parse_mode="HTML", reply_markup=kb.mods_submenu_kb())


@router.message(F.text == "➖ Снять модератора")
async def ask_del_mod(message: Message, state: FSMContext) -> None:
    if not is_admin(await db.get_user(message.from_user.id)):
        return
    await state.set_state(AdminModFSM.del_mod)
    await message.answer("Введите ID или @username для снятия роли:", reply_markup=kb.cancel_kb("ru"))


@router.message(AdminModFSM.del_mod)
async def finish_del_mod(message: Message, state: FSMContext) -> None:
    if not is_admin(await db.get_user(message.from_user.id)):
        await state.clear()
        return
    target = await db.find_user_by_query(message.text or "")
    await state.clear()
    if not target:
        return await message.answer("❌ Пользователь не найден.", reply_markup=kb.mods_submenu_kb())
    await db.update_user(target["user_id"], role="user")
    await message.answer(f"✅ Роль модератора снята с <code>{target['user_id']}</code>.", parse_mode="HTML", reply_markup=kb.mods_submenu_kb())


@router.message(F.text == "📋 Список модераторов")
async def list_mods(message: Message) -> None:
    if not is_admin(await db.get_user(message.from_user.id)):
        return
    mods = await db.pool.fetch("SELECT user_id, username, name FROM users WHERE role = 'moderator'")
    if not mods:
        return await message.answer("Модераторов пока нет.", reply_markup=kb.mods_submenu_kb())
    lines = [
        f"• <code>{m['user_id']}</code> (@{html.escape(m['username'] or '-')}) — {html.escape(m['name'] or '-')}"
        for m in mods
    ]
    await message.answer("🛡 <b>Модераторы:</b>\n" + "\n".join(lines), parse_mode="HTML", reply_markup=kb.mods_submenu_kb())


# --- VIP вручную и сброс рефералов ---
@router.message(F.text == "👑 Выдать VIP / Сброс реф")
async def vip_ref_menu(message: Message) -> None:
    if not is_admin(await db.get_user(message.from_user.id)):
        return
    await message.answer("VIP и рефералы:", reply_markup=kb.vip_ref_submenu_kb())


@router.message(F.text == "👑 Выдать VIP вручную")
async def ask_grant_vip(message: Message, state: FSMContext) -> None:
    if not is_admin(await db.get_user(message.from_user.id)):
        return
    await state.set_state(AdminModFSM.grant_vip_target)
    await message.answer("Введите ID или @username пользователя:", reply_markup=kb.cancel_kb("ru"))


@router.message(AdminModFSM.grant_vip_target)
async def ask_grant_vip_days(message: Message, state: FSMContext) -> None:
    if not is_admin(await db.get_user(message.from_user.id)):
        await state.clear()
        return
    target = await db.find_user_by_query(message.text or "")
    if not target:
        return await message.answer("❌ Не найден. Введите снова:", reply_markup=kb.cancel_kb("ru"))
    await state.update_data(vip_uid=target["user_id"])
    await state.set_state(AdminModFSM.grant_vip_days)
    await message.answer("Введите количество дней (или <code>0</code> для вечного VIP):", parse_mode="HTML")


@router.message(AdminModFSM.grant_vip_days)
async def finish_grant_vip(message: Message, state: FSMContext) -> None:
    if not is_admin(await db.get_user(message.from_user.id)):
        await state.clear()
        return
    data = await state.get_data()
    uid = data["vip_uid"]
    raw = (message.text or "").strip()
    if not raw.isdigit():
        return await message.answer("Введите число дней (например 7, 30 или 0):")
    days = int(raw)
    await db.grant_vip_days(uid, days, lifetime=(days == 0))
    await state.clear()
    target = await db.get_user(uid)
    t_lang = db.rec_get(target, "lang") or "ru"
    notify_txt = t(t_lang, "vip_granted_lifetime_notify") if days == 0 else t(t_lang, "vip_granted_days_notify", days=days)
    await safe_send_message(message.bot, uid, notify_txt, context="manual_grant_vip")
    await message.answer(f"👑 VIP выдан пользователю <code>{uid}</code>.", parse_mode="HTML", reply_markup=kb.vip_ref_submenu_kb())


@router.message(F.text == "🧹 Обнулить накрученные рефералы")
async def ask_reset_ref(message: Message, state: FSMContext) -> None:
    if not is_admin(await db.get_user(message.from_user.id)):
        return
    await state.set_state(AdminModFSM.reset_ref_target)
    await message.answer("Введите ID или @username для обнуления счётчика рефералов:", reply_markup=kb.cancel_kb("ru"))


@router.message(AdminModFSM.reset_ref_target)
async def finish_reset_ref(message: Message, state: FSMContext) -> None:
    if not is_admin(await db.get_user(message.from_user.id)):
        await state.clear()
        return
    target = await db.find_user_by_query(message.text or "")
    await state.clear()
    if not target:
        return await message.answer("❌ Пользователь не найден.", reply_markup=kb.vip_ref_submenu_kb())
    await db.update_user(target["user_id"], referrals_count=0, referral_rewards_given=0)
    await message.answer(
        f"🧹 Рефералы и счётчик выданных наград пользователя <code>{target['user_id']}</code> обнулены.",
        parse_mode="HTML",
        reply_markup=kb.vip_ref_submenu_kb(),
    )


# --- Рассылка ---
@router.message(F.text == "📢 Пиар (Рассылка)")
async def ask_broadcast_audience(message: Message, state: FSMContext) -> None:
    if not is_admin(await db.get_user(message.from_user.id)):
        return
    await state.set_state(AdminModFSM.broadcast_audience)
    await message.answer("Выберите аудиторию рассылки:", reply_markup=kb.broadcast_audience_kb())


@router.message(AdminModFSM.broadcast_audience)
async def ask_broadcast_content(message: Message, state: FSMContext) -> None:
    if not is_admin(await db.get_user(message.from_user.id)):
        await state.clear()
        return
    txt = (message.text or "").strip()
    valid = {"👥 Все", "👨 Парни", "👩 Девушки", "🇷🇺 ru", "🇺🇿 uz", "🇰🇿 kz", "🇰🇬 kg", "🇹🇲 tm", "🇦🇿 az"}
    if txt not in valid:
        return await message.answer("Выберите кнопку из списка:", reply_markup=kb.broadcast_audience_kb())
    await state.update_data(audience=txt)
    await state.set_state(AdminModFSM.broadcast_content)
    await message.answer("Отправьте пост для рассылки (текст, фото или видео):", reply_markup=kb.cancel_kb("ru"))


@router.message(AdminModFSM.broadcast_content)
async def run_broadcast(message: Message, state: FSMContext) -> None:
    if not is_admin(await db.get_user(message.from_user.id)):
        await state.clear()
        return
    data = await state.get_data()
    aud = data.get("audience", "👥 Все")
    await state.clear()

    if aud == "👨 Парни":
        rows = await db.pool.fetch("SELECT user_id FROM users WHERE is_banned = FALSE AND gender = 'M'")
    elif aud == "👩 Девушки":
        rows = await db.pool.fetch("SELECT user_id FROM users WHERE is_banned = FALSE AND gender = 'F'")
    elif aud.split()[-1] in ("ru", "uz", "kz", "kg", "tm", "az"):
        lang_code = aud.split()[-1]
        rows = await db.pool.fetch("SELECT user_id FROM users WHERE is_banned = FALSE AND lang = $1", lang_code)
    else:
        rows = await db.pool.fetch("SELECT user_id FROM users WHERE is_banned = FALSE")

    await message.answer(f"🚀 Запускаю рассылку по {len(rows)} пользователям...", reply_markup=kb.admin_panel_kb())
    sent = 0
    blocked = 0
    failed = 0
    for r in rows:
        ok, err = await safe_copy_message(
            message.bot,
            target_chat_id=r["user_id"],
            from_chat_id=message.chat.id,
            message_id=message.message_id,
            context="broadcast",
        )
        if ok:
            sent += 1
        elif err == "forbidden":
            blocked += 1
        else:
            failed += 1
        await asyncio.sleep(0.05)
    await message.answer(
        f"✅ Рассылка завершена.\nДоставлено: <b>{sent}/{len(rows)}</b>\n"
        f"Заблокировали бота: <b>{blocked}</b>\nОшибок: <b>{failed}</b>",
        parse_mode="HTML",
    )


# --- Платежи и возвраты ---
async def _perform_star_refund(bot: Bot, payment_id: int) -> tuple[bool, str]:
    pay = await db.claim_payment_for_refund(payment_id)
    if not pay:
        return False, "❌ Платёж не найден или уже обработан."
    try:
        await bot.refund_star_payment(
            user_id=pay["user_id"],
            telegram_payment_charge_id=pay["telegram_payment_charge_id"],
        )
    except Exception as e:
        logger.error("refund_star_payment failed for payment #%s: %s", payment_id, e)
        await db.revert_payment_refund_processing(payment_id, pay["prev_status"])
        return False, f"⚠️ Ошибка Telegram API при возврате #{payment_id}: {html.escape(str(e))}"

    finalized = await db.finalize_payment_refund(payment_id)
    if not finalized:
        logger.error("finalize_payment_refund returned None for payment #%s after API success", payment_id)
        return False, f"⚠️ Звёзды возвращены по #{payment_id}, но не удалось обновить запись в БД — проверьте вручную!"

    target = await db.get_user(pay["user_id"])
    t_lang = db.rec_get(target, "lang") or "ru"
    await safe_send_message(
        bot,
        pay["user_id"],
        t(t_lang, "refund_done_notify", amount=pay["amount"], payment_id=pay["id"]),
        context=f"refund_done:{payment_id}",
    )
    return True, f"✅ Возврат {pay['amount']}⭐ по платежу #{pay['id']} выполнен, срок VIP скорректирован."


@router.message(F.text == "💳 Платежи и возвраты")
async def payments_menu(message: Message) -> None:
    if not is_admin(await db.get_user(message.from_user.id)):
        return
    await message.answer("Управление платежами Telegram Stars:", reply_markup=kb.payments_submenu_kb())


@router.message(F.text == "⏳ Список запросов возврата")
async def list_pending_refunds(message: Message) -> None:
    if not is_admin(await db.get_user(message.from_user.id)):
        return
    rows = await db.get_pending_refunds()
    if not rows:
        return await message.answer("Запросов на возврат нет.", reply_markup=kb.payments_submenu_kb())
    await message.answer(f"⏳ Активных запросов возврата: <b>{len(rows)}</b>", parse_mode="HTML", reply_markup=kb.payments_submenu_kb())
    for r in rows:
        txt = (
            f"💸 Платёж <code>#{r['id']}</code>\n"
            f"Юзер: <code>{r['user_id']}</code> | Тариф: <b>{html.escape(str(r['tariff']))}</b>\n"
            f"Сумма: <b>{r['amount']} ⭐</b> | Статус: <b>{r['status']}</b>"
        )
        await message.answer(txt, parse_mode="HTML", reply_markup=kb.admin_refund_inline(r["id"]))


@router.callback_query(F.data.startswith("adm_refund_ok:"))
async def cb_admin_refund_approve(call: CallbackQuery) -> None:
    if not is_admin(await db.get_user(call.from_user.id)):
        return await call.answer("Недостаточно прав.", show_alert=True)
    try:
        pid = int(call.data.split(":", 1)[1])
    except (IndexError, ValueError):
        return await call.answer("Некорректный ID.", show_alert=True)
    await call.answer("Обрабатываю возврат...")
    ok, msg = await _perform_star_refund(call.bot, pid)
    try:
        await call.message.edit_text(msg, parse_mode="HTML")
    except Exception as e:
        logger.warning("Failed to edit refund message #%s: %s", pid, e)
        await call.message.answer(msg, parse_mode="HTML")
    if not ok:
        logger.warning("Admin refund approve failed for #%s: %s", pid, msg)


@router.callback_query(F.data.startswith("adm_refund_no:"))
async def cb_admin_refund_reject(call: CallbackQuery) -> None:
    if not is_admin(await db.get_user(call.from_user.id)):
        return await call.answer("Недостаточно прав.", show_alert=True)
    try:
        pid = int(call.data.split(":", 1)[1])
    except (IndexError, ValueError):
        return await call.answer("Некорректный ID.", show_alert=True)
    pay = await db.reject_payment_refund(pid)
    if not pay:
        return await call.answer("Этот платёж уже обработан.", show_alert=True)
    await call.answer("Запрос отклонён.")
    target = await db.get_user(pay["user_id"])
    t_lang = db.rec_get(target, "lang") or "ru"
    await safe_send_message(
        call.bot,
        pay["user_id"],
        t(t_lang, "refund_rejected_notify", payment_id=pay["id"]),
        context=f"refund_reject:{pid}",
    )
    msg = f"⚪ Запрос возврата по платежу #{pid} отклонён (пользователь уведомлён)."
    try:
        await call.message.edit_text(msg, parse_mode="HTML")
    except Exception as e:
        logger.warning("Failed to edit refund rejection message #%s: %s", pid, e)
        await call.message.answer(msg, parse_mode="HTML")


@router.message(F.text == "🔍 Поиск платежей пользователя")
async def ask_search_payments(message: Message, state: FSMContext) -> None:
    if not is_admin(await db.get_user(message.from_user.id)):
        return
    await state.set_state(AdminModFSM.search_payments)
    await message.answer("Введите ID или @username пользователя:", reply_markup=kb.cancel_kb("ru"))


@router.message(AdminModFSM.search_payments)
async def do_search_payments(message: Message, state: FSMContext) -> None:
    if not is_admin(await db.get_user(message.from_user.id)):
        await state.clear()
        return
    target = await db.find_user_by_query(message.text or "")
    await state.clear()
    if not target:
        return await message.answer("❌ Пользователь не найден.", reply_markup=kb.payments_submenu_kb())
    rows = await db.pool.fetch(
        "SELECT id, tariff, amount, status, created_at FROM payments WHERE user_id = $1 ORDER BY created_at DESC",
        target["user_id"],
    )
    if not rows:
        return await message.answer("Платежей у пользователя нет.", reply_markup=kb.payments_submenu_kb())
    lines = [f"• ID: <code>{r['id']}</code> | {r['tariff']} | {r['amount']}⭐ | статус: <b>{r['status']}</b>" for r in rows]
    await message.answer("\n".join(lines), parse_mode="HTML", reply_markup=kb.payments_submenu_kb())


@router.message(F.text == "💸 Оформить возврат по ID")
async def ask_refund_id(message: Message, state: FSMContext) -> None:
    if not is_admin(await db.get_user(message.from_user.id)):
        return
    await state.set_state(AdminModFSM.refund_id)
    await message.answer("Введите числовой ID платежа из базы:", reply_markup=kb.cancel_kb("ru"))


@router.message(AdminModFSM.refund_id)
async def execute_refund(message: Message, state: FSMContext) -> None:
    if not is_admin(await db.get_user(message.from_user.id)):
        await state.clear()
        return
    raw = (message.text or "").strip()
    await state.clear()
    if not raw.isdigit():
        return await message.answer("❌ Нужен числовой ID платежа.", reply_markup=kb.payments_submenu_kb())
    _, msg = await _perform_star_refund(message.bot, int(raw))
    await message.answer(msg, parse_mode="HTML", reply_markup=kb.payments_submenu_kb())
