import logging
from datetime import datetime, timezone
from aiogram import Router, F, Bot
from aiogram.types import Message, LabeledPrice, PreCheckoutQuery

import config
import db
from locales import t, match_btn
from keyboards import vip_menu_kb, refunds_kb, dm_url_inline, stars_pay_inline

router = Router()

TARIFF_BTN_MAP = {
    "btn_vip_w": "week",
    "btn_vip_m": "month",
    "btn_vip_q": "quarter",
    "btn_vip_y": "year",
    "btn_vip_f": "forever",
}


def vip_status_text(user: dict) -> str:
    if user.get("is_lifetime_vip"):
        return "🟣 Навсегда"
    until = user.get("vip_until")
    if until:
        if until.tzinfo is None:
            until = until.replace(tzinfo=timezone.utc)
        if until > datetime.now(timezone.utc):
            return f"VIP до {until.strftime('%d.%m.%Y %H:%M UTC')}"
    return "Free"


@router.message(F.text.func(lambda txt: match_btn(txt, "btn_m4") or (txt or "").strip() == "4"))
async def open_vip_menu(message: Message) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    lang = user.get("lang") or "ru"
    await message.answer(
        t(lang, "vip_menu_title", status=vip_status_text(user)),
        reply_markup=vip_menu_kb(lang),
    )


@router.message(F.text.func(lambda txt: match_btn(txt, "btn_vip_ref")))
async def show_referral_link(message: Message, bot: Bot) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    lang = user.get("lang") or "ru"
    me = await bot.get_me()
    link = f"https://t.me/{me.username}?start={user.get('ref_code')}"
    await message.answer(
        t(lang, "ref_info", link=link, count=user.get("referrals_count") or 0),
        reply_markup=vip_menu_kb(lang),
    )


@router.message(F.text.func(lambda txt: any(match_btn(txt, k) for k in TARIFF_BTN_MAP)))
async def send_vip_invoice(message: Message, bot: Bot) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    lang = user.get("lang") or "ru"
    txt = message.text or ""
    tariff_key = None
    for btn_key, tk in TARIFF_BTN_MAP.items():
        if match_btn(txt, btn_key):
            tariff_key = tk
            break
    if not tariff_key:
        return
    tariff = config.VIP_TARIFFS[tariff_key]
    title = f"VIP ({tariff_key})"
    desc = f"VIP {'Forever' if tariff['lifetime'] else str(tariff['days']) + ' days'}"
    await bot.send_invoice(
        chat_id=message.chat.id,
        title=title,
        description=desc,
        payload=f"vip:{tariff_key}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=title, amount=tariff["amount"])],
        reply_markup=stars_pay_inline(lang, tariff["amount"]),
    )


@router.pre_checkout_query()
async def process_pre_checkout(query: PreCheckoutQuery) -> None:
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def process_successful_payment(message: Message) -> None:
    sp = message.successful_payment
    payload = sp.invoice_payload or ""
    if not payload.startswith("vip:"):
        return
    parts = payload.split(":")
    tariff_key = parts[1] if len(parts) > 1 else ""
    tariff = config.VIP_TARIFFS.get(tariff_key)
    if not tariff:
        return
    user = await db.apply_vip_payment(
        user_id=message.from_user.id,
        charge_id=sp.telegram_payment_charge_id,
        tariff=tariff_key,
        amount=sp.total_amount,
        days=tariff["days"],
        lifetime=tariff["lifetime"],
    )
    if not user:
        raise RuntimeError("The paying user no longer exists")
    lang = (user or {}).get("lang") or "ru"
    await message.answer(t(lang, "vip_granted"), reply_markup=vip_menu_kb(lang))


@router.message(F.text.func(lambda txt: match_btn(txt, "btn_vip_refunds")))
async def show_refunds_menu(message: Message) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    lang = user.get("lang") or "ru"
    payments = await db.get_user_payments(user["user_id"])
    if not payments:
        await message.answer(t(lang, "refund_empty"), reply_markup=vip_menu_kb(lang))
        return
    now = datetime.now(timezone.utc)
    refundable = []
    lines = ["<b>Ваши платежи Stars:</b>"]
    for p in payments:
        dl = p["refund_deadline"]
        if dl.tzinfo is None:
            dl = dl.replace(tzinfo=timezone.utc)
        rem_h = max(0, int((dl - now).total_seconds() // 3600))
        st_map = {"paid": "🟢 Оплачено", "pending_refund": "🟡 Ожидание возврата", "refunded": "🔴 Возвращено"}
        lines.append(f"#{p['id']} | {p['tariff']} | {p['amount']} ⭐ | {st_map.get(p['status'], p['status'])} | окно: {rem_h}ч")
        if p["status"] == "paid" and dl > now:
            refundable.append(p)
    await message.answer("\n".join(lines), reply_markup=refunds_kb(lang, refundable))


@router.message(F.text.func(lambda txt: match_btn(txt, "refund_btn")))
async def request_refund(message: Message, bot: Bot) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    lang = user.get("lang") or "ru"
    payments = await db.get_user_payments(user["user_id"])
    now = datetime.now(timezone.utc)
    eligible = None
    for p in payments:
        dl = p["refund_deadline"]
        if dl.tzinfo is None:
            dl = dl.replace(tzinfo=timezone.utc)
        if p["status"] == "paid" and dl > now:
            eligible = p
            break
    if not eligible:
        await message.answer(t(lang, "refund_empty"), reply_markup=vip_menu_kb(lang))
        return
    requested = await db.request_payment_refund(user["user_id"], eligible["id"])
    if not requested:
        await message.answer(t(lang, "refund_not_eligible"), reply_markup=vip_menu_kb(lang))
        return
    if config.ADMIN_ID:
        try:
            await bot.send_message(
                config.ADMIN_ID,
                f"💸 Запрос возврата Stars!\nПлатёж #{requested['id']} | User ID: <code>{user['user_id']}</code> | {requested['amount']} ⭐",
                parse_mode="HTML",
            )
        except Exception as e:
            logging.getLogger(__name__).warning("Failed to notify admin about refund request #%s: %s", requested["id"], e)
    kb = dm_url_inline(t(lang, "btn_contact_admin"), config.ADMIN_USERNAME) if config.ADMIN_USERNAME else None
    await message.answer(t(lang, "refund_requested"), reply_markup=kb)
