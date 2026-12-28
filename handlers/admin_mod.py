import re
from typing import Optional, Tuple
from aiogram import Router, F, Bot
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, BufferedInputFile

import config
import db
from keyboards import (
    admin_panel_kb,
    mod_panel_kb,
    verify_action_kb,
    report_action_kb,
    mods_submenu_kb,
    vip_ref_submenu_kb,
    payments_submenu_kb,
    broadcast_audience_kb,
    cancel_kb,
    main_menu_kb,
)
from locales import match_btn
from states import AdminModState

router = Router()


def is_admin(user_id: int) -> bool:
    return user_id == config.ADMIN_ID


async def is_staff(user_id: int) -> bool:
    if is_admin(user_id):
        return True
    u = await db.get_user(user_id)
    return bool(u and u.get("role") == "moderator")


async def staff_kb(user_id: int):
    return admin_panel_kb() if is_admin(user_id) else mod_panel_kb()


def parse_ban_duration(text: str) -> Tuple[Optional[int], bool]:
    """
    Parses Russian/plain text duration like '1 час', '6 часов', '1 день', '7 дней', 'навсегда'.
    Returns (duration_seconds, is_permanent).
    """
    s = text.strip().lower()
    if any(k in s for k in ("навсегда", "perm", "forever", "умрбод", "мәңгі")):
        return None, True
    m = re.search(r"(\d+)\s*(мин|min|час|ч|hour|h|дн|ден|д|day|d)?", s)
    if not m:
        return 86400, False
    val = int(m.group(1))
    unit = (m.group(2) or "д").lower()
    if unit.startswith(("мин", "min")):
        return val * 60, False
    if unit.startswith(("час", "ч", "hour", "h")):
        return val * 3600, False
    return val * 86400, False


# --- Open Panels ---
@router.message(F.text.func(lambda txt: match_btn(txt, "btn_admin")))
async def open_admin_panel(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    await state.clear()
    await message.answer("👑 Админ-панель:", reply_markup=admin_panel_kb())


@router.message(F.text.func(lambda txt: match_btn(txt, "btn_mod")))
async def open_mod_panel(message: Message, state: FSMContext) -> None:
    if not await is_staff(message.from_user.id):
        return
    await state.clear()
    await message.answer("🛡 Панель модератора:", reply_markup=mod_panel_kb())


# --- 1. Stats (Admin) ---
@router.message(F.text == "🔵 Статистика")
async def admin_stats(message: Message) -> None:
    if not is_admin(message.from_user.id):
        return
    s = await db.get_stats()
    txt = (
        f"📊 <b>Статистика:</b>\n"
        f"Всего: <b>{s['total']}</b> (👨 {s['males']} / 👩 {s['females']})\n"
        f"Возраст: 12–17: <b>{s['teens']}</b> | 18–35: <b>{s['adults']}</b>\n"
        f"Верифицированы ☑️: <b>{s['verified']}</b>\n"
        f"Активные анкеты: <b>{s['active']}</b>\n"
        f"Онлайн 24ч: <b>{s['online_24h']}</b>\n"
        f"VIP: <b>{s['vips']}</b>\n"
        f"Реф. ссылок: <b>{s['ref_links']}</b> | Приглашено: <b>{s['ref_invited']}</b>\n"
        f"Заработано: <b>{s['stars_earned']} ⭐</b>\n"
        f"На проверке: <b>{s['pending_verify']}</b> | Жалоб: <b>{s['pending_reports']}</b>\n"
        f"Языки: <code>{s['by_lang']}</code>"
    )
    await message.answer(txt, reply_markup=admin_panel_kb())


# --- 2. Export .txt report (Admin) ---
@router.message(F.text == "🟢 Выгрузить .txt отчёт")
async def admin_export_txt(message: Message) -> None:
    if not is_admin(message.from_user.id):
        return
    report = await db.generate_txt_report()
    file = BufferedInputFile(report.encode("utf-8"), filename="matchbot_report.txt")
    await message.answer_document(file, caption="📄 UTF-8 отчёт сформирован.")


# --- 3. Broadcast Wizard (Admin) ---
@router.message(F.text == "🟣 Пиар (Рассылка)")
async def broadcast_start(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    await state.set_state(AdminModState.broadcast_audience)
    await message.answer("Выберите аудиторию рассылки:", reply_markup=broadcast_audience_kb())


@router.message(AdminModState.broadcast_audience)
async def broadcast_audience(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    txt = (message.text or "").strip()
    if txt == "🔴 Отмена":
        await state.clear()
        return await message.answer("Отменено.", reply_markup=admin_panel_kb())
    aud_map = {"👥 Все": "all", "👨 Парни": "male", "👩 Девушки": "female"}
    audience = aud_map.get(txt, txt if txt in config.SUPPORTED_LANGS else None)
    if not audience:
        return await message.answer("Выберите из кнопок.", reply_markup=broadcast_audience_kb())
    await state.update_data(audience=audience)
    await state.set_state(AdminModState.broadcast_content)
    await message.answer("Отправьте пост (текст, фото, видео или video_note):", reply_markup=cancel_kb("ru"))


@router.message(AdminModState.broadcast_content)
async def broadcast_send(message: Message, state: FSMContext, bot: Bot) -> None:
    if not is_admin(message.from_user.id):
        return
    if message.text and match_btn(message.text, "btn_cancel"):
        await state.clear()
        return await message.answer("Отменено.", reply_markup=admin_panel_kb())
    data = await state.get_data()
    recipients = await db.get_broadcast_recipients(data["audience"])
    ok = 0
    fail = 0
    for uid in recipients:
        try:
            await message.copy_to(uid)
            ok += 1
        except Exception:
            fail += 1
    await state.clear()
    await message.answer(f"🟣 Рассылка завершена.\n✅ Доставлено: {ok}\n❌ Ошибок: {fail}", reply_markup=admin_panel_kb())


# --- 4. Gender & Age Verification Queue (Admin + Mod) ---
@router.message(F.text == "🎥 Проверка анкет")
async def next_verification(message: Message, state: FSMContext) -> None:
    if not await is_staff(message.from_user.id):
        return
    item = await db.get_next_pending_verification()
    if not item:
        return await message.answer("🟢 Очередь проверки пуста.", reply_markup=await staff_kb(message.from_user.id))
    await state.update_data(verify_user_id=item["user_id"])
    g = "👨 Парень" if item.get("gender") == "male" else "👩 Девушка"
    caption = (
        f"🎥 <b>Проверка анкеты</b>\n"
        f"ID: <code>{item['user_id']}</code> | @{item.get('username') or '—'}\n"
        f"Имя: {item.get('name')} | Возраст: <b>{item.get('age')}</b>\n"
        f"Пол: <b>{g}</b>"
    )
    if item.get("photo_file_id"):
        await message.answer_photo(photo=item["photo_file_id"], caption=caption, reply_markup=verify_action_kb())
    else:
        await message.answer(caption, reply_markup=verify_action_kb())
    if item.get("verify_video_file_id"):
        await message.answer_video_note(video_note=item["verify_video_file_id"])


@router.message(F.text == "🟢 Пропустить")
async def staff_approve_or_skip(message: Message, state: FSMContext, bot: Bot) -> None:
    if not await is_staff(message.from_user.id):
        return
    data = await state.get_data()
    if data.get("verify_user_id"):
        uid = data["verify_user_id"]
        await db.update_user(uid, is_verified=True, verify_status="approved")
        await state.update_data(verify_user_id=None)
        try:
            await bot.send_message(uid, "☑️ Ваша анкета прошла проверку пола и возраста!")
        except Exception:
            pass
        await message.answer("🟢 Анкета подтверждена (☑️).")
        return await next_verification(message, state)
    if data.get("report_target_id"):
        await db.resolve_reports_for_target(data["report_target_id"], "dismissed")
        await state.update_data(report_target_id=None)
        await message.answer("🟢 Жалоба пропущена.")
        return await next_report(message, state)


@router.message(F.text == "🔴 Бан")
async def staff_queue_ban_prompt(message: Message, state: FSMContext) -> None:
    if not await is_staff(message.from_user.id):
        return
    data = await state.get_data()
    if data.get("verify_user_id"):
        await state.set_state(AdminModState.verify_ban_duration)
        await message.answer("Введите срок бана (напр.: <code>1 час</code>, <code>6 часов</code>, <code>1 день</code>, <code>7 дней</code>, <code>навсегда</code>):", reply_markup=cancel_kb("ru"))
    elif data.get("report_target_id"):
        await state.set_state(AdminModState.report_ban_duration)
        await message.answer("Введите срок бана (напр.: <code>1 час</code>, <code>1 день</code>, <code>7 дней</code>, <code>навсегда</code>):", reply_markup=cancel_kb("ru"))


@router.message(AdminModState.verify_ban_duration)
async def verify_ban_apply(message: Message, state: FSMContext, bot: Bot) -> None:
    if not await is_staff(message.from_user.id):
        return
    if match_btn(message.text or "", "btn_cancel"):
        await state.set_state(None)
        return await message.answer("Отменено.", reply_markup=await staff_kb(message.from_user.id))
    data = await state.get_data()
    uid = data.get("verify_user_id")
    secs, is_perm = parse_ban_duration(message.text or "1 день")
    await db.apply_ban(uid, secs, is_perm, reason="Нарушение проверки пола/возраста")
    if config.ADMIN_ID and message.from_user.id != config.ADMIN_ID:
        try:
            await bot.send_message(config.ADMIN_ID, f"🛡 Мод {message.from_user.id} забанил {uid} (проверка): {message.text}")
        except Exception:
            pass
    await state.update_data(verify_user_id=None)
    await state.set_state(None)
    await message.answer(f"🔴 Пользователь {uid} заблокирован ({message.text}).")
    return await next_verification(message, state)


# --- 5. Reports Queue (Admin + Mod) ---
@router.message(F.text.in_(("🚨 Жалобы", "🚨 Следующая жалоба")))
async def next_report(message: Message, state: FSMContext) -> None:
    if not await is_staff(message.from_user.id):
        return
    r = await db.get_next_pending_report()
    if not r:
        return await message.answer("🟢 Новых жалоб нет.", reply_markup=await staff_kb(message.from_user.id))
    await state.update_data(report_target_id=r["target_id"], verify_user_id=None)
    caption = (
        f"🚨 <b>Жалоба #{r['id']}</b>\n"
        f"Цель ID: <code>{r['target_id']}</code> | @{r.get('target_username') or '—'}\n"
        f"{r.get('target_name')}, {r.get('target_age')}\n"
        f"Причина: {r.get('reason')}"
    )
    if r.get("target_photo"):
        await message.answer_photo(photo=r["target_photo"], caption=caption, reply_markup=report_action_kb())
    else:
        await message.answer(caption, reply_markup=report_action_kb())


@router.message(F.text == "🟡 Скрыть анкету")
async def report_hide_profile(message: Message, state: FSMContext) -> None:
    if not await is_staff(message.from_user.id):
        return
    data = await state.get_data()
    tid = data.get("report_target_id")
    if tid:
        await db.update_user(tid, is_active=False)
        await db.resolve_reports_for_target(tid, "resolved")
        await state.update_data(report_target_id=None)
        await message.answer(f"🟡 Анкета {tid} скрыта.")
    return await next_report(message, state)


@router.message(AdminModState.report_ban_duration)
async def report_ban_apply(message: Message, state: FSMContext, bot: Bot) -> None:
    if not await is_staff(message.from_user.id):
        return
    if match_btn(message.text or "", "btn_cancel"):
        await state.set_state(None)
        return await message.answer("Отменено.", reply_markup=await staff_kb(message.from_user.id))
    data = await state.get_data()
    tid = data.get("report_target_id")
    secs, is_perm = parse_ban_duration(message.text or "1 день")
    await db.apply_ban(tid, secs, is_perm, reason="По жалобе")
    await db.resolve_reports_for_target(tid, "resolved")
    if config.ADMIN_ID and message.from_user.id != config.ADMIN_ID:
        try:
            await bot.send_message(config.ADMIN_ID, f"🛡 Мод {message.from_user.id} забанил {tid} (жалоба): {message.text}")
        except Exception:
            pass
    await state.update_data(report_target_id=None)
    await state.set_state(None)
    await message.answer(f"🔴 Пользователь {tid} забанен.")
    return await next_report(message, state)


# --- Inspect User (Admin + Mod) ---
@router.message(F.text == "🔵 Пробить анкету")
async def inspect_start(message: Message, state: FSMContext) -> None:
    if not await is_staff(message.from_user.id):
        return
    await state.set_state(AdminModState.inspect_target)
    await message.answer("Введите ID или @username:", reply_markup=cancel_kb("ru"))


@router.message(AdminModState.inspect_target)
async def inspect_show(message: Message, state: FSMContext) -> None:
    if not await is_staff(message.from_user.id):
        return
    if match_btn(message.text or "", "btn_cancel"):
        await state.clear()
        return await message.answer("Отменено.", reply_markup=await staff_kb(message.from_user.id))
    u = await db.get_user_by_identifier(message.text or "")
    await state.clear()
    if not u:
        return await message.answer("Пользователь не найден.", reply_markup=await staff_kb(message.from_user.id))
    rc = await db.get_user_reports_count(u["user_id"])
    txt = (
        f"🔵 <b>Аудит ID {u['user_id']}</b>\n"
        f"Username: @{u.get('username') or '—'}\n"
        f"Имя/возраст/пол: {u.get('name')} / {u.get('age')} / {u.get('gender')}\n"
        f"Язык/Страна: {u.get('lang')} / {u.get('country_code')} | Город: {u.get('city') or '—'}\n"
        f"Верификация: {'☑️' if u.get('is_verified') else '—'} | Жалоб: {rc}\n"
        f"VIP: {db.is_user_vip(u)} | Бан: {db.is_user_banned(u)}"
    )
    await message.answer(txt, reply_markup=await staff_kb(message.from_user.id))


# --- Direct Ban / Unban (Admin + Mod) ---
@router.message(F.text == "🔴 Забанить")
async def direct_ban_start(message: Message, state: FSMContext) -> None:
    if not await is_staff(message.from_user.id):
        return
    await state.set_state(AdminModState.ban_target)
    await message.answer("Введите ID или @username для бана:", reply_markup=cancel_kb("ru"))


@router.message(AdminModState.ban_target)
async def direct_ban_target(message: Message, state: FSMContext) -> None:
    if not await is_staff(message.from_user.id):
        return
    if match_btn(message.text or "", "btn_cancel"):
        await state.clear()
        return await message.answer("Отменено.", reply_markup=await staff_kb(message.from_user.id))
    u = await db.get_user_by_identifier(message.text or "")
    if not u:
        return await message.answer("Не найден. Повторите:")
    await state.update_data(ban_uid=u["user_id"])
    await state.set_state(AdminModState.ban_duration)
    await message.answer("Срок бана (например: <code>1 час</code>, <code>1 день</code>, <code>навсегда</code>):")


@router.message(AdminModState.ban_duration)
async def direct_ban_duration(message: Message, state: FSMContext) -> None:
    if match_btn(message.text or "", "btn_cancel"):
        await state.clear()
        return await message.answer("Отменено.", reply_markup=await staff_kb(message.from_user.id))
    await state.update_data(ban_dur_text=message.text or "1 день")
    await state.set_state(AdminModState.ban_reason)
    await message.answer("Причина бана:")


@router.message(AdminModState.ban_reason)
async def direct_ban_apply(message: Message, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    uid = data["ban_uid"]
    secs, is_perm = parse_ban_duration(data["ban_dur_text"])
    reason = (message.text or "Нарушение правил")[:200]
    await db.apply_ban(uid, secs, is_perm, reason=reason)
    if config.ADMIN_ID and message.from_user.id != config.ADMIN_ID:
        try:
            await bot.send_message(config.ADMIN_ID, f"🛡 Мод {message.from_user.id} забанил {uid} ({data['ban_dur_text']}): {reason}")
        except Exception:
            pass
    await state.clear()
    await message.answer(f"🔴 Забанен {uid} ({data['ban_dur_text']}).", reply_markup=await staff_kb(message.from_user.id))


@router.message(F.text == "🟢 Разбанить")
async def direct_unban_start(message: Message, state: FSMContext) -> None:
    if not await is_staff(message.from_user.id):
        return
    await state.set_state(AdminModState.unban_target)
    await message.answer("Введите ID или @username для разбана:", reply_markup=cancel_kb("ru"))


@router.message(AdminModState.unban_target)
async def direct_unban_apply(message: Message, state: FSMContext, bot: Bot) -> None:
    if match_btn(message.text or "", "btn_cancel"):
        await state.clear()
        return await message.answer("Отменено.", reply_markup=await staff_kb(message.from_user.id))
    u = await db.get_user_by_identifier(message.text or "")
    await state.clear()
    if not u:
        return await message.answer("Не найден.", reply_markup=await staff_kb(message.from_user.id))
    await db.unban_user(u["user_id"])
    if config.ADMIN_ID and message.from_user.id != config.ADMIN_ID:
        try:
            await bot.send_message(config.ADMIN_ID, f"🛡 Мод {message.from_user.id} разбанил {u['user_id']}.")
        except Exception:
            pass
    await message.answer(f"🟢 Разбанен {u['user_id']}.", reply_markup=await staff_kb(message.from_user.id))


# --- 8. Moderators Submenu (Admin) ---
@router.message(F.text == "🟡 Модераторы")
async def mods_submenu(message: Message) -> None:
    if not is_admin(message.from_user.id):
        return
    await message.answer("🟡 Управление модераторами:", reply_markup=mods_submenu_kb())


@router.message(F.text == "🟢 Назначить модератора")
async def mod_add_start(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    await state.set_state(AdminModState.mod_add_target)
    await message.answer("Введите ID или @username:", reply_markup=cancel_kb("ru"))


@router.message(AdminModState.mod_add_target)
async def mod_add_done(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    if match_btn(message.text or "", "btn_cancel"):
        await state.clear()
        return await message.answer("Отменено.", reply_markup=admin_panel_kb())
    u = await db.get_user_by_identifier(message.text or "")
    await state.clear()
    if not u:
        return await message.answer("Не найден.", reply_markup=admin_panel_kb())
    await db.update_user(u["user_id"], role="moderator")
    await message.answer(f"🟢 Назначен модератором: {u['user_id']}", reply_markup=admin_panel_kb())


@router.message(F.text == "🔴 Снять модератора")
async def mod_remove_start(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    await state.set_state(AdminModState.mod_remove_target)
    await message.answer("Введите ID или @username:", reply_markup=cancel_kb("ru"))


@router.message(AdminModState.mod_remove_target)
async def mod_remove_done(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    if match_btn(message.text or "", "btn_cancel"):
        await state.clear()
        return await message.answer("Отменено.", reply_markup=admin_panel_kb())
    u = await db.get_user_by_identifier(message.text or "")
    await state.clear()
    if not u:
        return await message.answer("Не найден.", reply_markup=admin_panel_kb())
    await db.update_user(u["user_id"], role="user")
    await message.answer(f"🔴 Снят с модераторов: {u['user_id']}", reply_markup=admin_panel_kb())


@router.message(F.text == "🔵 Список модераторов")
async def mod_list(message: Message) -> None:
    if not is_admin(message.from_user.id):
        return
    mods = await db.get_moderators()
    if not mods:
        return await message.answer("Модераторов пока нет.", reply_markup=mods_submenu_kb())
    lines = [f"• <code>{m['user_id']}</code> @{m['username'] or '—'} ({m['name'] or '—'})" for m in mods]
    await message.answer("\n".join(lines), reply_markup=mods_submenu_kb())


# --- 9. Grant VIP / Reset Ref (Admin) ---
@router.message(F.text == "👑 Выдать VIP / Сброс реф")
async def vip_ref_submenu(message: Message) -> None:
    if not is_admin(message.from_user.id):
        return
    await message.answer("👑 VIP и рефералы:", reply_markup=vip_ref_submenu_kb())


@router.message(F.text == "🟣 Выдать VIP вручную")
async def vip_grant_start(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    await state.set_state(AdminModState.vip_grant_target)
    await message.answer("Введите ID или @username:", reply_markup=cancel_kb("ru"))


@router.message(AdminModState.vip_grant_target)
async def vip_grant_target(message: Message, state: FSMContext) -> None:
    if match_btn(message.text or "", "btn_cancel"):
        await state.clear()
        return await message.answer("Отменено.", reply_markup=admin_panel_kb())
    u = await db.get_user_by_identifier(message.text or "")
    if not u:
        return await message.answer("Не найден.")
    await state.update_data(vip_uid=u["user_id"])
    await state.set_state(AdminModState.vip_grant_days)
    await message.answer("Введите количество дней (или <code>навсегда</code>):")


@router.message(AdminModState.vip_grant_days)
async def vip_grant_apply(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    txt = (message.text or "").strip().lower()
    if "навсегда" in txt or "forever" in txt:
        await db.grant_vip(data["vip_uid"], lifetime=True)
        res = "навсегда"
    elif txt.isdigit():
        await db.grant_vip(data["vip_uid"], days=int(txt))
        res = f"{txt} дн."
    else:
        return await message.answer("Введите число дней или «навсегда»:")
    await state.clear()
    await message.answer(f"🟣 VIP выдан {data['vip_uid']} ({res}).", reply_markup=admin_panel_kb())


@router.message(F.text == "🟡 Обнулить накрученные рефералы")
async def ref_reset_start(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    await state.set_state(AdminModState.ref_reset_target)
    await message.answer("Введите ID или @username:", reply_markup=cancel_kb("ru"))


@router.message(AdminModState.ref_reset_target)
async def ref_reset_apply(message: Message, state: FSMContext) -> None:
    if match_btn(message.text or "", "btn_cancel"):
        await state.clear()
        return await message.answer("Отменено.", reply_markup=admin_panel_kb())
    u = await db.get_user_by_identifier(message.text or "")
    await state.clear()
    if not u:
        return await message.answer("Не найден.", reply_markup=admin_panel_kb())
    await db.reset_user_referrals(u["user_id"])
    await message.answer(f"🟡 Рефералы обнулены у {u['user_id']}.", reply_markup=admin_panel_kb())


# --- 10. Payments & Refunds (Admin) ---
@router.message(F.text == "💸 Платежи и возвраты")
async def payments_submenu(message: Message) -> None:
    if not is_admin(message.from_user.id):
        return
    await message.answer("💸 Управление Stars:", reply_markup=payments_submenu_kb())


@router.message(F.text == "🟡 Список запросов возврата")
async def list_pending_refunds(message: Message) -> None:
    if not is_admin(message.from_user.id):
        return
    rows = await db.get_pending_refunds()
    if not rows:
        return await message.answer("Запросов возврата нет.", reply_markup=payments_submenu_kb())
    lines = [f"#{r['id']} | User {r['user_id']} (@{r['username'] or '—'}) | {r['tariff']} | {r['amount']} ⭐" for r in rows]
    await message.answer("\n".join(lines), reply_markup=payments_submenu_kb())


@router.message(F.text == "🔵 Поиск платежей пользователя")
async def payment_lookup_start(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    await state.set_state(AdminModState.payment_lookup)
    await message.answer("Введите ID или @username:", reply_markup=cancel_kb("ru"))


@router.message(AdminModState.payment_lookup)
async def payment_lookup_show(message: Message, state: FSMContext) -> None:
    if match_btn(message.text or "", "btn_cancel"):
        await state.clear()
        return await message.answer("Отменено.", reply_markup=payments_submenu_kb())
    u = await db.get_user_by_identifier(message.text or "")
    await state.clear()
    if not u:
        return await message.answer("Не найден.", reply_markup=payments_submenu_kb())
    ps = await db.get_user_payments(u["user_id"])
    if not ps:
        return await message.answer("Платежей нет.", reply_markup=payments_submenu_kb())
    lines = [f"#{p['id']} | {p['tariff']} | {p['amount']} ⭐ | {p['status']}" for p in ps]
    await message.answer("\n".join(lines), reply_markup=payments_submenu_kb())


@router.message(F.text == "🔴 Оформить возврат по ID")
async def payment_refund_start(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    await state.set_state(AdminModState.payment_refund_id)
    await message.answer("Введите числовой ID платежа (#):", reply_markup=cancel_kb("ru"))


@router.message(AdminModState.payment_refund_id)
async def payment_refund_execute(message: Message, state: FSMContext, bot: Bot) -> None:
    if not is_admin(message.from_user.id):
        return
    if match_btn(message.text or "", "btn_cancel"):
        await state.clear()
        return await message.answer("Отменено.", reply_markup=payments_submenu_kb())
    txt = (message.text or "").strip().lstrip("#")
    if not txt.isdigit():
        return await message.answer("Введите число:")
    p = await db.get_payment_by_id(int(txt))
    await state.clear()
    if not p or p["status"] == "refunded":
        return await message.answer("Платёж не найден или уже возвращён.", reply_markup=payments_submenu_kb())
    try:
        await bot.refund_star_payment(
            user_id=p["user_id"],
            telegram_payment_charge_id=p["telegram_payment_charge_id"],
        )
        await db.set_payment_status(p["id"], "refunded")
        await db.revoke_vip_days(p["user_id"], p["days_granted"], p["tariff"] == "forever")
        await message.answer(f"🟢 Возврат #{p['id']} выполнен ({p['amount']} ⭐), VIP отозван.", reply_markup=admin_panel_kb())
    except Exception as e:
        await message.answer(f"🔴 Ошибка Telegram API: {e}", reply_markup=payments_submenu_kb())
