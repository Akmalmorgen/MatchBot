import logging
from datetime import datetime, timezone
from typing import Any
from aiogram import Router, F, Bot
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, LabeledPrice, PreCheckoutQuery

import config
import db
from locales import t, match_btn
from keyboards import vip_menu_kb, refunds_kb, stars_pay_inline

logger = logging.getLogger(__name__)
router = Router()

TARIFF_BTN_MAP = {
    "btn_vip_w": "week",
    "btn_vip_m": "month",
    "btn_vip_q": "quarter",
    "btn_vip_y": "year",
    "btn_vip_f": "forever",
}


def vip_status_text(user: Any, lang: str = "ru") -> str:
    if db.rec_get(user, "is_lifetime_vip"):
        return t(lang, "vip_status_lifetime")
    until = db.rec_get(user, "vip_until")
    if until:
        if until.tzinfo is None:
            until = until.replace(tzinfo=timezone.utc)
        if until.astimezone(timezone.utc) > datetime.now(timezone.utc):
            date_str = until.astimezone(timezone.utc).strftime("%d.%m.%Y %H:%M UTC")
            return t(lang, "vip_status_active", date=date_str)
    return t(lang, "vip_status_inactive")


def _parse_vip_tariff(payload: str):
    if not payload or not payload.startswith("vip:"):
        return None, None
    parts = payload.split(":")
    tariff_key = parts[1] if len(parts) > 1 else ""
    tariff = config.VIP_TARIFFS.get(tariff_key)
    return (tariff_key, tariff) if tariff else (None, None)


async def show_user_refunds(message: Message, user: Any) -> None:
    lang = db.rec_get(user, "lang") or "ru"
    payments = await db.get_user_payments(user["user_id"])
    if not payments:
        await message.answer(t(lang, "refund_empty"), reply_markup=vip_menu_kb(lang))
        return
    now = datetime.now(timezone.utc)
    refundable = []
    lines = [t(lang, "refund_list_title")]
    st_map = {
        "paid": t(lang, "refund_status_paid"),
        "pending_refund": t(lang, "refund_status_pending"),
        "refund_requested": t(lang, "refund_status_pending"),
        "refund_processing": t(lang, "refund_status_processing"),
        "refunded": t(lang, "refund_status_refunded"),
        "rejected_refund": t(lang, "refund_status_rejected"),
    }
    for p in payments:
        dl = db.rec_get(p, "refund_deadline")
        if dl and dl.tzinfo is None:
            dl = dl.replace(tzinfo=timezone.utc)
        rem_h = max(0, int((dl - now).total_seconds() // 3600)) if dl else 0
        status_key = db.rec_get(p, "status") or "paid"
        status_lbl = st_map.get(status_key, status_key)
        lines.append(
            f"#{p['id']} | {p['tariff']} | {p['amount']} ⭐ | {status_lbl} | {t(lang, 'refund_window_hours', hours=rem_h)}"
        )
        if status_key == "paid" and dl and dl > now:
            refundable.append(p)
    markup = refunds_kb(lang, refundable) if refundable else vip_menu_kb(lang)
    await message.answer("\n".join(lines), reply_markup=markup)


@router.message(F.text.func(lambda txt: match_btn(txt, "btn_m4") or (txt or "").strip() == "2"))
async def open_vip_menu(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    lang = db.rec_get(user, "lang") or "ru"
    from handlers.user import VipMenuFSM
    await state.set_state(VipMenuFSM.menu)
    await message.answer(
        t(lang, "vip_menu_title", status=vip_status_text(user, lang)),
        reply_markup=vip_menu_kb(lang),
    )


@router.message(F.text.func(lambda txt: match_btn(txt, "btn_vip_ref")))
async def show_referral_link(message: Message, bot: Bot) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    lang = db.rec_get(user, "lang") or "ru"
    me = await bot.get_me()
    ref_code = await db.ensure_ref_code(user["user_id"])
    link = f"https://t.me/{me.username}?start={ref_code}"
    await message.answer(
        t(lang, "ref_info", link=link, count=db.rec_get(user, "referrals_count") or 0),
        reply_markup=vip_menu_kb(lang),
    )


@router.message(F.text.func(lambda txt: any(match_btn(txt, k) for k in TARIFF_BTN_MAP)))
async def send_vip_invoice(message: Message, bot: Bot) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    lang = db.rec_get(user, "lang") or "ru"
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
    tariff_key, tariff = _parse_vip_tariff(query.invoice_payload or "")
    if not tariff:
        logger.warning("Rejected pre_checkout with invalid payload=%r from %s", query.invoice_payload, query.from_user.id)
        return await query.answer(ok=False, error_message="Некорректный тариф.")
    if query.currency != "XTR" or query.total_amount != tariff["amount"]:
        logger.warning(
            "Rejected pre_checkout mismatch user=%s tariff=%s currency=%s amount=%s expected=%s",
            query.from_user.id, tariff_key, query.currency, query.total_amount, tariff["amount"],
        )
        return await query.answer(ok=False, error_message="Неверная сумма оплаты.")
    user = await db.get_user(query.from_user.id)
    if not user or db.is_user_banned(user):
        return await query.answer(ok=False, error_message="Аккаунт недоступен для оплаты.")
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def process_successful_payment(message: Message) -> None:
    sp = message.successful_payment
    tariff_key, tariff = _parse_vip_tariff(sp.invoice_payload or "")
    if not tariff:
        logger.warning("Ignored successful_payment with unknown payload=%r", sp.invoice_payload)
        return
    if hasattr(sp, "currency") and sp.currency and sp.currency != "XTR":
        logger.warning("Ignored successful_payment with non-XTR currency=%r", sp.currency)
        return
    if sp.total_amount != tariff["amount"]:
        logger.warning(
            "Amount mismatch on successful_payment user=%s tariff=%s got=%s expected=%s",
            message.from_user.id, tariff_key, sp.total_amount, tariff["amount"],
        )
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
    lang = db.rec_get(user, "lang") or "ru"
    await message.answer(t(lang, "vip_granted"), reply_markup=vip_menu_kb(lang))


@router.message(F.text.func(lambda txt: match_btn(txt, "btn_vip_refunds")))
async def show_refunds_menu(message: Message) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    await show_user_refunds(message, user)
