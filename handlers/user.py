import html
import logging
import re
from datetime import datetime, timezone
from typing import Optional

from aiogram import Router, F
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, ReplyKeyboardRemove, LabeledPrice, PreCheckoutQuery

import config
import db
import keyboards as kb
from locales import t, match_btn, translate_text, country_label

logger = logging.getLogger(__name__)
router = Router()

VIP_PLANS = {
    "vip_w": (7, 60, "VIP 1 неделя"),
    "vip_m": (30, 120, "VIP 1 месяц"),
    "vip_q": (90, 280, "VIP 3 месяца"),
    "vip_y": (365, 450, "VIP 1 год"),
    "vip_f": (36500, 1000, "VIP Навсегда"),
}

COUNTRY_HINTS = {
    "uz": "UZ", "узбекистан": "UZ", "o'zbekiston": "UZ", "o‘zbekiston": "UZ", "uzbekistan": "UZ", "özbekistan": "UZ",
    "ru": "RU", "россия": "RU", "rossiya": "RU", "ресей": "RU", "орусия": "RU", "russiýa": "RU", "rusiya": "RU", "russia": "RU",
    "kz": "KZ", "казахстан": "KZ", "qozog'iston": "KZ", "qozog‘iston": "KZ", "қазақстан": "KZ", "kazakhstan": "KZ", "qazaxıstan": "KZ",
    "kg": "KG", "кыргызстан": "KG", "киргизия": "KG", "qirg'iziston": "KG", "qirg‘iziston": "KG", "kyrgyzstan": "KG", "qırğızıstan": "KG",
    "tm": "TM", "туркменистан": "TM", "туркмения": "TM", "turkmaniston": "TM", "түрікменстан": "TM", "türkmenistan": "TM", "turkmenistan": "TM",
    "az": "AZ", "азербайджан": "AZ", "ozarbayjon": "AZ", "әзербайжан": "AZ", "azerbaýjan": "AZ", "azərbaycan": "AZ", "azerbaijan": "AZ",
}


class RegFSM(StatesGroup):
    lang = State()
    rules = State()
    name = State()
    age = State()
    gender = State()
    target_gender = State()
    photo = State()
    verify_video = State()
    bio = State()
    geo = State()
    username_check = State()


class EditFSM(StatesGroup):
    photo = State()
    bio = State()
    geo = State()


class FeedFSM(StatesGroup):
    superlike = State()
    report = State()


def _detect_country_code(country_text: str, fallback: str = "UZ") -> str:
    low = country_text.strip().lower()
    for key, code in COUNTRY_HINTS.items():
        if key in low:
            return code
    return fallback


def _parse_country_city(raw: str, fallback_country: str = "UZ"):
    parts = [p.strip() for p in (raw or "").split(",") if p.strip()]
    if len(parts) < 2:
        return None
    country_part = parts[0]
    city_part = ", ".join(parts[1:])
    if len(country_part) < 2 or len(city_part) < 2:
        return None
    code = _detect_country_code(country_part, fallback_country)
    pretty = f"{country_part}, {city_part}"
    return code, pretty


def _online_status(last_active: Optional[str], lang: str) -> str:
    if not last_active:
        return t(lang, "online_recent")
    try:
        dt = datetime.fromisoformat(last_active.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        diff = (datetime.now(timezone.utc) - dt).total_seconds()
        if diff < 300:
            return t(lang, "online_now")
        if diff < 86400:
            return t(lang, "online_today")
    except Exception:
        pass
    return t(lang, "online_recent")


def _vip_badge(user) -> str:
    if not db.is_vip_active(user):
        return ""
    return " 👑" if user["gender"] == "female" else " 💎"


def _verify_badge(user) -> str:
    return " ☑️" if user["is_verified"] else ""


async def _format_card_caption(target, viewer) -> str:
    v_lang = viewer["lang"] or "ru"
    t_lang = target["lang"] or "ru"
    name = html.escape(target["name"] or "User")
    age = target["age"] or ""
    city = html.escape(target["city"] or country_label(target["country"] or "UZ", v_lang))
    online = _online_status(target["last_active"], v_lang)
    bio_raw = target["bio"] or ""
    bio_tr = await translate_text(bio_raw, t_lang, v_lang) if bio_raw else ""
    bio_line = f"\n\n{html.escape(bio_tr)}" if bio_tr else ""
    return (
        f"<b>{name}, {age}</b>{_verify_badge(target)}{_vip_badge(target)}\n"
        f"📍 {city} • {online}"
        f"{bio_line}"
    )


async def send_reg_step(message: Message, state: FSMContext, user, is_start: bool = False) -> None:
    lang = user["lang"] or "ru"
    step = user["reg_step"]

    if step == "lang":
        await state.set_state(RegFSM.lang)
        prompt_key = "welcome_new" if is_start else "choose_lang"
        await message.answer(t(lang, prompt_key), reply_markup=kb.lang_kb())
    elif step == "rules":
        await state.set_state(RegFSM.rules)
        await message.answer(t(lang, "rules_text"), reply_markup=kb.rules_kb(lang))
    elif step == "name":
        await state.set_state(RegFSM.name)
        await message.answer(t(lang, "ask_name"), reply_markup=ReplyKeyboardRemove())
    elif step == "age":
        await state.set_state(RegFSM.age)
        await message.answer(t(lang, "ask_age"), reply_markup=ReplyKeyboardRemove())
    elif step == "gender":
        await state.set_state(RegFSM.gender)
        await message.answer(t(lang, "ask_gender"), reply_markup=kb.gender_kb(lang))
    elif step == "target_gender":
        await state.set_state(RegFSM.target_gender)
        await message.answer(t(lang, "ask_target_gender"), reply_markup=kb.target_gender_kb(lang))
    elif step == "photo":
        await state.set_state(RegFSM.photo)
        await message.answer(t(lang, "ask_photo"), reply_markup=ReplyKeyboardRemove())
    elif step == "verify_video":
        await state.set_state(RegFSM.verify_video)
        await message.answer(t(lang, "ask_verify_video"), reply_markup=ReplyKeyboardRemove())
    elif step == "bio":
        await state.set_state(RegFSM.bio)
        await message.answer(t(lang, "ask_bio"), reply_markup=kb.skip_kb(lang))
    elif step == "geo":
        await state.set_state(RegFSM.geo)
        await message.answer(t(lang, "ask_geo"), reply_markup=kb.geo_kb(lang))
    elif step == "username_check":
        await finalize_registration(message, state, user)


async def finalize_registration(message: Message, state: FSMContext, user) -> None:
    lang = user["lang"] or "ru"
    uname = (message.from_user.username or "").strip().lstrip("@")
    if not uname:
        await db.update_user(user["user_id"], reg_step="username_check")
        await state.set_state(RegFSM.username_check)
        await message.answer(t(lang, "username_missing"), reply_markup=kb.check_username_kb(lang))
        return

    await db.update_user(user["user_id"], username=uname, reg_step="completed")
    await state.clear()
    updated = await db.get_user(user["user_id"])

    # Начисление реферала после полной регистрации
    if updated and updated["referred_by"]:
        reward_days = await db.try_credit_referral(updated["user_id"])
        if reward_days:
            inviter = await db.get_user(updated["referred_by"])
            if inviter:
                inv_lang = inviter["lang"] or "ru"
                try:
                    await message.bot.send_message(
                        inviter["user_id"],
                        t(inv_lang, "ref_reward", count=inviter["referral_count"], days=reward_days),
                    )
                except Exception:
                    pass

    await message.answer(
        t(lang, "reg_done"),
        reply_markup=kb.main_menu_kb(lang, updated["user_id"], updated["role"]),
    )


# ==================== /start ====================

@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    parts = (message.text or "").split(maxsplit=1)
    ref_arg = parts[1].strip() if len(parts) > 1 else None
    user = await db.ensure_user(message.from_user.id, message.from_user.username, ref_code_arg=ref_arg)

    if user["reg_step"] != "completed":
        return await send_reg_step(message, state, user, is_start=True)

    lang = user["lang"] or "ru"
    display_name = html.escape(user["name"] or message.from_user.first_name or "друг")
    await message.answer(
        t(lang, "welcome_back", name=display_name),
        reply_markup=kb.main_menu_kb(lang, user["user_id"], user["role"]),
    )


# ==================== СМЕНА ЯЗЫКА ====================

@router.message(F.text.func(lambda txt: match_btn(txt, "btn_lang")))
async def btn_change_lang(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = (user["lang"] if user else "ru") or "ru"
    await message.answer(t(lang, "choose_lang"), reply_markup=kb.lang_kb())


@router.callback_query(F.data.startswith("set_lang:"))
async def cb_set_lang(call: CallbackQuery, state: FSMContext) -> None:
    lang = call.data.split(":", 1)[1]
    user = await db.ensure_user(call.from_user.id, call.from_user.username)
    await call.answer()

    if user["reg_step"] in ("lang", None):
        await db.update_user(user["user_id"], lang=lang, reg_step="rules")
        user = await db.get_user(user["user_id"])
        await send_reg_step(call.message, state, user)
    else:
        await db.update_user(user["user_id"], lang=lang)
        user = await db.get_user(user["user_id"])
        if user["reg_step"] != "completed":
            await send_reg_step(call.message, state, user)
        else:
            await call.message.answer(
                t(lang, "main_menu_title"),
                reply_markup=kb.main_menu_kb(lang, user["user_id"], user["role"]),
            )


# ==================== РЕГИСТРАЦИЯ ====================

@router.message(RegFSM.rules)
async def reg_rules(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    if not match_btn(message.text or "", "btn_accept_rules"):
        await message.answer(t(lang, "rules_text"), reply_markup=kb.rules_kb(lang))
        return
    await db.update_user(user["user_id"], rules_accepted=1, reg_step="name")
    user = await db.get_user(user["user_id"])
    await send_reg_step(message, state, user)


@router.message(RegFSM.name)
async def reg_name(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    name = (message.text or "").strip()
    if len(name) < 2 or len(name) > 30:
        await message.answer(t(lang, "ask_name"))
        return
    await db.update_user(user["user_id"], name=name, reg_step="age")
    user = await db.get_user(user["user_id"])
    await send_reg_step(message, state, user)


@router.message(RegFSM.age)
async def reg_age(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    raw = (message.text or "").strip()
    if not raw.isdigit() or not (12 <= int(raw) <= 35):
        await message.answer(t(lang, "bad_age"))
        return
    age = int(raw)
    age_group = "minor" if age < 18 else "adult"
    await db.update_user(user["user_id"], age=age, age_group=age_group, reg_step="gender")
    user = await db.get_user(user["user_id"])
    await send_reg_step(message, state, user)


@router.message(RegFSM.gender)
async def reg_gender(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    txt = message.text or ""
    if match_btn(txt, "btn_male"):
        gender = "male"
    elif match_btn(txt, "btn_female"):
        gender = "female"
    else:
        await message.answer(t(lang, "ask_gender"), reply_markup=kb.gender_kb(lang))
        return
    await db.update_user(user["user_id"], gender=gender, reg_step="target_gender")
    user = await db.get_user(user["user_id"])
    await send_reg_step(message, state, user)


@router.message(RegFSM.target_gender)
async def reg_target_gender(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    txt = message.text or ""
    if match_btn(txt, "btn_target_male"):
        tg = "male"
    elif match_btn(txt, "btn_target_female"):
        tg = "female"
    elif match_btn(txt, "btn_target_all"):
        tg = "all"
    else:
        await message.answer(t(lang, "ask_target_gender"), reply_markup=kb.target_gender_kb(lang))
        return
    await db.update_user(user["user_id"], target_gender=tg, reg_step="photo")
    user = await db.get_user(user["user_id"])
    await send_reg_step(message, state, user)


@router.message(RegFSM.photo)
async def reg_photo(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    if not message.photo:
        await message.answer(t(lang, "ask_photo"))
        return
    best = message.photo[-1]
    if await db.is_photo_duplicate(best.file_unique_id, user["user_id"]):
        await message.answer(t(lang, "photo_duplicate"))
        return
    await db.update_user(
        user["user_id"],
        photo_id=best.file_id,
        photo_unique_id=best.file_unique_id,
        reg_step="verify_video",
    )
    user = await db.get_user(user["user_id"])
    await send_reg_step(message, state, user)


@router.message(RegFSM.verify_video)
async def reg_verify_video(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    if not message.video_note or message.forward_date or message.forward_from:
        await message.answer(t(lang, "bad_verify_video"))
        return

    await db.create_verification(user["user_id"], message.video_note.file_id)
    await db.update_user(user["user_id"], reg_step="bio")

    # Уведомление админам/модераторам на проверку кружочка
    staff_ids = await db.get_staff_ids()
    caption = (
        f"🎥 <b>Проверка кружочка</b>\n"
        f"ID: <code>{user['user_id']}</code> | {html.escape(user['name'] or '')}, {user['age']} ({user['gender']})"
    )
    for sid in staff_ids:
        try:
            await message.bot.send_video_note(sid, message.video_note.file_id)
            await message.bot.send_message(sid, caption, reply_markup=kb.verify_review_kb(user["user_id"]))
        except Exception:
            pass

    await message.answer(t(lang, "verify_queued"))
    user = await db.get_user(user["user_id"])
    await send_reg_step(message, state, user)


@router.message(RegFSM.bio)
async def reg_bio(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    txt = (message.text or "").strip()
    if match_btn(txt, "btn_skip"):
        bio = ""
    else:
        if len(txt) > 400:
            await message.answer(t(lang, "bio_too_long", count=len(txt)))
            return
        bio = txt
    await db.update_user(user["user_id"], bio=bio, reg_step="geo")
    user = await db.get_user(user["user_id"])
    await send_reg_step(message, state, user)


@router.message(RegFSM.geo)
async def reg_geo(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    parsed = _parse_country_city(message.text or "", user["country"] or "UZ")
    if not parsed:
        await message.answer(t(lang, "geo_bad_format"))
        return
    code, pretty = parsed
    await db.update_user(user["user_id"], country=code, city=pretty, reg_step="username_check")
    await message.answer(t(lang, "geo_updated", loc=html.escape(pretty)))
    user = await db.get_user(user["user_id"])
    await finalize_registration(message, state, user)


@router.callback_query(F.data == "check_username")
async def cb_check_username(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    user = await db.get_user(call.from_user.id)
    if not user:
        return
    await finalize_registration(call.message, state, user)


# ==================== ЛЕНТА АНКЕТ ====================

async def show_next_profile(message: Message, viewer) -> None:
    lang = viewer["lang"] or "ru"
    is_vip = db.is_vip_active(viewer)
    if not is_vip:
        viewed = await db.get_today_views(viewer["user_id"])
        if viewed >= config.DAILY_FREE_VIEWS:
            await message.answer(
                t(lang, "daily_limit_reached"),
                reply_markup=kb.main_menu_kb(lang, viewer["user_id"], viewer["role"]),
            )
            return

    candidate = await db.get_next_candidate(viewer)
    if not candidate:
        await message.answer(
            t(lang, "feed_empty"),
            reply_markup=kb.main_menu_kb(lang, viewer["user_id"], viewer["role"]),
        )
        return

    await db.record_view(viewer["user_id"], candidate["user_id"])
    caption = await _format_card_caption(candidate, viewer)
    markup = kb.feed_card_kb(candidate["user_id"], lang, is_vip=is_vip)

    if candidate["photo_id"]:
        try:
            await message.answer_photo(candidate["photo_id"], caption=caption, reply_markup=markup)
            return
        except Exception:
            pass
    await message.answer(caption, reply_markup=markup)


@router.message(F.text.func(lambda txt: match_btn(txt, "btn_m1")))
async def menu_feed(message: Message, state: FSMContext) -> None:
    await state.clear()
    user = await db.get_user(message.from_user.id)
    if not user or user["reg_step"] != "completed":
        return await cmd_start(message, state)
    await show_next_profile(message, user)


@router.callback_query(F.data == "feed_menu")
async def cb_feed_menu(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    await state.clear()
    user = await db.get_user(call.from_user.id)
    lang = user["lang"] or "ru"
    await call.message.answer(
        t(lang, "main_menu_title"),
        reply_markup=kb.main_menu_kb(lang, user["user_id"], user["role"]),
    )


@router.callback_query(F.data.startswith("like:"))
async def cb_like(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    target_id = int(call.data.split(":", 1)[1])
    viewer = await db.get_user(call.from_user.id)
    lang = viewer["lang"] or "ru"
    is_match = await db.add_like(viewer["user_id"], target_id, is_super=False)
    target = await db.get_user(target_id)

    if target:
        t_lang = target["lang"] or "ru"
        if is_match:
            v_uname = (viewer["username"] or "").lstrip("@")
            t_uname = (target["username"] or "").lstrip("@")
            await call.message.answer(
                t(lang, "match_msg", name=html.escape(target["name"] or ""), age=target["age"] or ""),
                reply_markup=kb.dm_url_inline(t_uname, t(lang, "btn_write_dm")),
            )
            try:
                await call.bot.send_message(
                    target["user_id"],
                    t(t_lang, "match_msg", name=html.escape(viewer["name"] or ""), age=viewer["age"] or ""),
                    reply_markup=kb.dm_url_inline(v_uname, t(t_lang, "btn_write_dm")),
                )
            except Exception:
                pass
        else:
            try:
                await call.bot.send_message(target["user_id"], t(t_lang, "new_like_notify"))
            except Exception:
                pass

    await show_next_profile(call.message, viewer)


@router.callback_query(F.data.startswith("dislike:"))
async def cb_dislike(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    target_id = int(call.data.split(":", 1)[1])
    viewer = await db.get_user(call.from_user.id)
    await db.add_dislike(viewer["user_id"], target_id)
    await show_next_profile(call.message, viewer)


@router.callback_query(F.data == "rewind")
async def cb_rewind(call: CallbackQuery, state: FSMContext) -> None:
    viewer = await db.get_user(call.from_user.id)
    lang = viewer["lang"] or "ru"
    if not db.is_vip_active(viewer):
        await call.answer(t(lang, "vip_only"), show_alert=True)
        return
    await call.answer()
    prev_id = await db.pop_last_view(viewer["user_id"])
    if not prev_id:
        await show_next_profile(call.message, viewer)
        return
    candidate = await db.get_user(prev_id)
    if not candidate:
        await show_next_profile(call.message, viewer)
        return
    caption = await _format_card_caption(candidate, viewer)
    markup = kb.feed_card_kb(candidate["user_id"], lang, is_vip=True)
    if candidate["photo_id"]:
        await call.message.answer_photo(candidate["photo_id"], caption=caption, reply_markup=markup)
    else:
        await call.message.answer(caption, reply_markup=markup)


@router.callback_query(F.data.startswith("superlike:"))
async def cb_superlike(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    target_id = int(call.data.split(":", 1)[1])
    viewer = await db.get_user(call.from_user.id)
    lang = viewer["lang"] or "ru"
    await state.set_state(FeedFSM.superlike)
    await state.update_data(target_id=target_id)
    await call.message.answer(t(lang, "superlike_prompt"), reply_markup=kb.superlike_kb(lang, target_id))


@router.callback_query(F.data.startswith("ice:"))
async def cb_icebreaker(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    _, target_str, idx = call.data.split(":")
    target_id = int(target_str)
    viewer = await db.get_user(call.from_user.id)
    lang = viewer["lang"] or "ru"
    text = t(lang, f"ice{idx}")
    await _finish_superlike(call.message, state, viewer, target_id, msg_text=text)


@router.message(FeedFSM.superlike)
async def msg_superlike(message: Message, state: FSMContext) -> None:
    viewer = await db.get_user(message.from_user.id)
    lang = viewer["lang"] or "ru"
    data = await state.get_data()
    target_id = data.get("target_id")
    if match_btn(message.text or "", "btn_cancel"):
        await state.clear()
        await message.answer(
            t(lang, "main_menu_title"),
            reply_markup=kb.main_menu_kb(lang, viewer["user_id"], viewer["role"]),
        )
        return

    is_vip = db.is_vip_active(viewer)
    if (message.voice or message.video_note) and not is_vip:
        await message.answer(t(lang, "vip_only"))
        return

    media_type = None
    media_id = None
    msg_text = None
    if message.voice:
        media_type = "voice"
        media_id = message.voice.file_id
    elif message.video_note:
        media_type = "video_note"
        media_id = message.video_note.file_id
    elif message.text:
        msg_text = message.text.strip()[:400]
    else:
        await message.answer(t(lang, "superlike_prompt"))
        return

    await _finish_superlike(message, state, viewer, target_id, msg_text=msg_text, media_type=media_type, media_id=media_id)


async def _finish_superlike(
    message: Message,
    state: FSMContext,
    viewer,
    target_id: int,
    msg_text: Optional[str] = None,
    media_type: Optional[str] = None,
    media_id: Optional[str] = None,
) -> None:
    await state.clear()
    lang = viewer["lang"] or "ru"
    is_match = await db.add_like(
        viewer["user_id"],
        target_id,
        is_super=True,
        message_text=msg_text,
        media_type=media_type,
        media_id=media_id,
    )
    await message.answer(
        t(lang, "superlike_sent"),
        reply_markup=kb.main_menu_kb(lang, viewer["user_id"], viewer["role"]),
    )
    target = await db.get_user(target_id)
    if target:
        t_lang = target["lang"] or "ru"
        if is_match:
            v_uname = (viewer["username"] or "").lstrip("@")
            t_uname = (target["username"] or "").lstrip("@")
            await message.answer(
                t(lang, "match_msg", name=html.escape(target["name"] or ""), age=target["age"] or ""),
                reply_markup=kb.dm_url_inline(t_uname, t(lang, "btn_write_dm")),
            )
            try:
                await message.bot.send_message(
                    target["user_id"],
                    t(t_lang, "match_msg", name=html.escape(viewer["name"] or ""), age=viewer["age"] or ""),
                    reply_markup=kb.dm_url_inline(v_uname, t(t_lang, "btn_write_dm")),
                )
            except Exception:
                pass
        else:
            try:
                await message.bot.send_message(target["user_id"], t(t_lang, "new_superlike_notify"))
            except Exception:
                pass
    await show_next_profile(message, viewer)


@router.callback_query(F.data.startswith("report:"))
async def cb_report(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    target_id = int(call.data.split(":", 1)[1])
    viewer = await db.get_user(call.from_user.id)
    lang = viewer["lang"] or "ru"
    await state.set_state(FeedFSM.report)
    await state.update_data(target_id=target_id)
    await call.message.answer(t(lang, "report_prompt"), reply_markup=kb.cancel_kb(lang))


@router.message(FeedFSM.report)
async def msg_report(message: Message, state: FSMContext) -> None:
    viewer = await db.get_user(message.from_user.id)
    lang = viewer["lang"] or "ru"
    data = await state.get_data()
    target_id = data.get("target_id")
    await state.clear()
    if match_btn(message.text or "", "btn_cancel"):
        await message.answer(
            t(lang, "main_menu_title"),
            reply_markup=kb.main_menu_kb(lang, viewer["user_id"], viewer["role"]),
        )
        return
    reason = (message.text or "Жалоба").strip()[:400]
    await db.create_report(viewer["user_id"], target_id, reason)
    await message.answer(
        t(lang, "report_sent"),
        reply_markup=kb.main_menu_kb(lang, viewer["user_id"], viewer["role"]),
    )
    await show_next_profile(message, viewer)


# ==================== КТО МЕНЯ ЛАЙКНУЛ ====================

@router.message(F.text.func(lambda txt: match_btn(txt, "btn_m3")))
async def menu_who_liked(message: Message, state: FSMContext) -> None:
    await state.clear()
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    if not db.is_vip_active(user):
        await message.answer(t(lang, "vip_only"))
        return
    await message.answer(t(lang, "likes_open_webapp"), reply_markup=kb.likes_webapp_kb(lang))


# ==================== МОЯ АНКЕТА ====================

@router.message(F.text.func(lambda txt: match_btn(txt, "btn_m2")))
async def menu_my_profile(message: Message, state: FSMContext) -> None:
    await state.clear()
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    caption = await _format_card_caption(user, user)
    if user["is_paused"]:
        caption += f"\n\n⏸ <i>{t(lang, 'profile_paused')}</i>"
    markup = kb.profile_edit_kb(lang, is_vip=db.is_vip_active(user))
    if user["photo_id"]:
        await message.answer_photo(user["photo_id"], caption=caption, reply_markup=markup)
    else:
        await message.answer(caption, reply_markup=markup)


@router.callback_query(F.data == "edit_photo")
async def cb_edit_photo(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    user = await db.get_user(call.from_user.id)
    lang = user["lang"] or "ru"
    await state.set_state(EditFSM.photo)
    await call.message.answer(t(lang, "ask_photo"), reply_markup=kb.cancel_kb(lang))


@router.message(EditFSM.photo)
async def msg_edit_photo(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    if match_btn(message.text or "", "btn_cancel"):
        await state.clear()
        await message.answer(
            t(lang, "main_menu_title"),
            reply_markup=kb.main_menu_kb(lang, user["user_id"], user["role"]),
        )
        return
    if not message.photo:
        await message.answer(t(lang, "ask_photo"))
        return
    best = message.photo[-1]
    if await db.is_photo_duplicate(best.file_unique_id, user["user_id"]):
        await message.answer(t(lang, "photo_duplicate"))
        return
    await db.update_user(user["user_id"], photo_id=best.file_id, photo_unique_id=best.file_unique_id)
    await state.clear()
    await message.answer(
        "✅",
        reply_markup=kb.main_menu_kb(lang, user["user_id"], user["role"]),
    )


@router.callback_query(F.data == "edit_bio")
async def cb_edit_bio(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    user = await db.get_user(call.from_user.id)
    lang = user["lang"] or "ru"
    await state.set_state(EditFSM.bio)
    await call.message.answer(t(lang, "ask_bio"), reply_markup=kb.cancel_kb(lang))


@router.message(EditFSM.bio)
async def msg_edit_bio(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    txt = (message.text or "").strip()
    if match_btn(txt, "btn_cancel"):
        await state.clear()
        await message.answer(
            t(lang, "main_menu_title"),
            reply_markup=kb.main_menu_kb(lang, user["user_id"], user["role"]),
        )
        return
    if len(txt) > 400:
        await message.answer(t(lang, "bio_too_long", count=len(txt)))
        return
    await db.update_user(user["user_id"], bio=txt)
    await state.clear()
    await message.answer(
        "✅",
        reply_markup=kb.main_menu_kb(lang, user["user_id"], user["role"]),
    )


@router.callback_query(F.data == "edit_geo")
async def cb_edit_geo(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    user = await db.get_user(call.from_user.id)
    lang = user["lang"] or "ru"
    await state.set_state(EditFSM.geo)
    await call.message.answer(t(lang, "ask_geo"), reply_markup=kb.geo_kb(lang))


@router.message(EditFSM.geo)
async def msg_edit_geo(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    if match_btn(message.text or "", "btn_cancel"):
        await state.clear()
        await message.answer(
            t(lang, "main_menu_title"),
            reply_markup=kb.main_menu_kb(lang, user["user_id"], user["role"]),
        )
        return
    parsed = _parse_country_city(message.text or "", user["country"] or "UZ")
    if not parsed:
        await message.answer(t(lang, "geo_bad_format"))
        return
    code, pretty = parsed
    await db.update_user(user["user_id"], country=code, city=pretty)
    await state.clear()
    await message.answer(
        t(lang, "geo_updated", loc=html.escape(pretty)),
        reply_markup=kb.main_menu_kb(lang, user["user_id"], user["role"]),
    )


@router.callback_query(F.data == "toggle_pause")
async def cb_toggle_pause(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    user = await db.get_user(call.from_user.id)
    lang = user["lang"] or "ru"
    new_val = 0 if user["is_paused"] else 1
    await db.update_user(user["user_id"], is_paused=new_val)
    await call.message.answer(t(lang, "profile_paused" if new_val else "profile_resumed"))


@router.callback_query(F.data == "vip_country")
async def cb_vip_country(call: CallbackQuery, state: FSMContext) -> None:
    user = await db.get_user(call.from_user.id)
    lang = user["lang"] or "ru"
    if not db.is_vip_active(user):
        await call.answer(t(lang, "vip_only"), show_alert=True)
        return
    await call.answer()
    await call.message.answer(t(lang, "btn_vip_country"), reply_markup=kb.vip_country_kb(lang))


@router.callback_query(F.data.startswith("set_search_country:"))
async def cb_set_search_country(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer("✅")
    code = call.data.split(":", 1)[1]
    user = await db.get_user(call.from_user.id)
    lang = user["lang"] or "ru"
    await db.update_user(user["user_id"], search_country=code)
    await call.message.answer(f"✅ {country_label(code, lang)}")


# ==================== VIP СТАТУС И STARS ====================

@router.message(F.text.func(lambda txt: match_btn(txt, "btn_m4")))
async def menu_vip(message: Message, state: FSMContext) -> None:
    await state.clear()
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    active = db.is_vip_active(user)
    status = f"Активен до {user['vip_until'][:10]}" if active and user["vip_until"] else "Не активен"
    await message.answer(
        t(lang, "vip_menu_title", status=status),
        reply_markup=kb.vip_kb(lang),
    )


@router.callback_query(F.data == "vip_ref")
async def cb_vip_ref(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    user = await db.get_user(call.from_user.id)
    lang = user["lang"] or "ru"
    me = await call.bot.get_me()
    link = f"https://t.me/{me.username}?start={user['ref_code']}"
    await call.message.answer(t(lang, "ref_info", link=link, count=user["referral_count"] or 0))


@router.callback_query(F.data.in_(VIP_PLANS.keys()))
async def cb_buy_vip(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    plan_key = call.data
    days, stars, title = VIP_PLANS[plan_key]
    await call.message.answer_invoice(
        title=title,
        description=f"VIP доступ на {days} дн.",
        payload=f"{plan_key}:{days}",
        currency="XTR",
        prices=[LabeledPrice(label=title, amount=stars)],
    )


@router.pre_checkout_query()
async def on_pre_checkout(query: PreCheckoutQuery) -> None:
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def on_successful_payment(message: Message) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    sp = message.successful_payment
    parts = (sp.invoice_payload or "").split(":")
    days = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 30
    await db.grant_vip_days(user["user_id"], days)
    await db.record_star_payment(
        user["user_id"],
        sp.total_amount,
        sp.invoice_payload,
        sp.telegram_payment_charge_id,
    )
    await message.answer(t(lang, "vip_granted"))


@router.callback_query(F.data == "vip_refunds")
async def cb_vip_refunds(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    user = await db.get_user(call.from_user.id)
    lang = user["lang"] or "ru"
    payments = await db.get_user_payments(user["user_id"])
    if not payments:
        await call.message.answer(t(lang, "refund_empty"))
        return
    await call.message.answer(t(lang, "refund_requested"), reply_markup=kb.refund_kb(lang, payments))


@router.callback_query(F.data.startswith("req_refund:"))
async def cb_req_refund(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    pay_id = int(call.data.split(":", 1)[1])
    user = await db.get_user(call.from_user.id)
    lang = user["lang"] or "ru"
    await db.request_refund(pay_id)
    await call.message.answer(
        t(lang, "refund_requested"),
        reply_markup=kb.contact_admin_kb(lang, config.OWNER_USERNAME),
    )


# ==================== ПОМОЩЬ ====================

@router.message(F.text.func(lambda txt: match_btn(txt, "btn_m5")))
async def menu_help(message: Message, state: FSMContext) -> None:
    await state.clear()
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    await message.answer(t(lang, "help_text"))
