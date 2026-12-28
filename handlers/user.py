import html
import socket
from datetime import datetime, timezone, date
from typing import Optional, Tuple
import aiohttp
from aiogram import Router, F
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import Message, ReplyKeyboardRemove

import config
import db
import matchmaking
from locales import t, LANG_NAMES, COUNTRY_LABELS, match_btn, country_label, translate_text
import keyboards as kb

router = Router()

COUNTRY_NAMES_MAP = {
    "узбекистан": ("UZ", "Узбекистан"),
    "uzbekistan": ("UZ", "Узбекистан"),
    "o'zbekiston": ("UZ", "Узбекистан"),
    "россия": ("RU", "Россия"),
    "russia": ("RU", "Россия"),
    "казахстан": ("KZ", "Казахстан"),
    "kazakhstan": ("KZ", "Казахстан"),
    "кыргызстан": ("KG", "Кыргызстан"),
    "kyrgyzstan": ("KG", "Кыргызстан"),
    "туркменистан": ("TM", "Туркменистан"),
    "turkmenistan": ("TM", "Туркменистан"),
    "азербайджан": ("AZ", "Азербайджан"),
    "azerbaijan": ("AZ", "Азербайджан"),
}

CITY_COUNTRY_HINTS = {
    "янгиюль": ("UZ", "Узбекистан"),
    "yangiyul": ("UZ", "Узбекистан"),
    "yangiyo'l": ("UZ", "Узбекистан"),
    "ташкент": ("UZ", "Узбекистан"),
    "tashkent": ("UZ", "Узбекистан"),
    "toshkent": ("UZ", "Узбекистан"),
    "ангрен": ("UZ", "Узбекистан"),
    "чирчик": ("UZ", "Узбекистан"),
    "самарканд": ("UZ", "Узбекистан"),
    "бухара": ("UZ", "Узбекистан"),
    "фергана": ("UZ", "Узбекистан"),
    "андижан": ("UZ", "Узбекистан"),
    "наманган": ("UZ", "Узбекистан"),
    "нукус": ("UZ", "Узбекистан"),
    "алматы": ("KZ", "Казахстан"),
    "астана": ("KZ", "Казахстан"),
    "шымкент": ("KZ", "Казахстан"),
    "бишкек": ("KG", "Кыргызстан"),
    "ош": ("KG", "Кыргызстан"),
    "ашхабад": ("TM", "Туркменистан"),
    "баку": ("AZ", "Азербайджан"),
    "москва": ("RU", "Россия"),
    "санкт-петербург": ("RU", "Россия"),
}


class EditProfileFSM(StatesGroup):
    photo = State()
    bio = State()
    geo = State()
    vip_country = State()


class FeedFSM(StatesGroup):
    superlike = State()
    report = State()


def parse_manual_location(raw_text: str) -> Tuple[str, str, str]:
    parts = [p.strip() for p in raw_text.split(",") if p.strip()]
    cc, c_name, city = "UZ", "Узбекистан", raw_text.strip()[:60]
    city_parts = []
    for p in parts:
        low = p.lower()
        if low in COUNTRY_NAMES_MAP:
            cc, c_name = COUNTRY_NAMES_MAP[low]
        else:
            if low in CITY_COUNTRY_HINTS:
                cc, c_name = CITY_COUNTRY_HINTS[low]
            city_parts.append(p)
    if city_parts:
        city = ", ".join(city_parts)[:60]
    return cc, c_name, city


async def reverse_geocode(lat: float, lon: float) -> Optional[Tuple[str, str, str]]:
    """
    Быстрое определение (country_code, country_name, city_name) через BigDataCloud
    с резервом через OpenStreetMap Nominatim (таймаут 4 сек, IPv4).
    """
    connector = aiohttp.TCPConnector(family=socket.AF_INET)
    timeout = aiohttp.ClientTimeout(total=4)
    try:
        async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
            bdc_url = "https://api.bigdatacloud.net/data/reverse-geocode-client"
            bdc_params = {"latitude": str(lat), "longitude": str(lon), "localityLanguage": "ru"}
            async with session.get(bdc_url, params=bdc_params) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    cc = (data.get("countryCode") or "").upper()
                    if cc in ("RU", "UZ", "KZ", "KG", "TM", "AZ"):
                        country_ru = COUNTRY_LABELS[cc]["ru"].split(" ", 1)[-1]
                        city = (data.get("city") or data.get("locality") or data.get("principalSubdivision") or "").strip()
                        return cc, country_ru, city

            nom_url = "https://nominatim.openstreetmap.org/reverse"
            nom_params = {"lat": str(lat), "lon": str(lon), "format": "jsonv2", "accept-language": "ru"}
            headers = {"User-Agent": "MatchBotTelegram/1.0"}
            async with session.get(nom_url, params=nom_params, headers=headers) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    addr = data.get("address", {})
                    cc = (addr.get("country_code") or "").upper()
                    if cc in ("RU", "UZ", "KZ", "KG", "TM", "AZ"):
                        country_ru = COUNTRY_LABELS[cc]["ru"].split(" ", 1)[-1]
                        city = (
                            addr.get("city")
                            or addr.get("town")
                            or addr.get("village")
                            or addr.get("county")
                            or addr.get("state")
                            or ""
                        ).strip()
                        return cc, country_ru, city
    except Exception:
        return None
    return None


def online_status_str(user_row, viewer_lang: str) -> str:
    last_act = user_row["last_active_at"]
    if not last_act:
        return t(viewer_lang, "online_recent")
    diff = datetime.now(timezone.utc) - last_act
    if diff.total_seconds() <= 900:
        return t(viewer_lang, "online_now")
    if diff.total_seconds() <= 86400:
        return t(viewer_lang, "online_today")
    return t(viewer_lang, "online_recent")


async def format_profile_card(candidate, viewer_lang: str, is_own: bool = False) -> str:
    is_vip = db.is_vip_record(candidate)
    badge = ""
    if is_vip:
        badge = "👑 " if candidate["gender"] == "F" else "💎 "
    verified = " ☑️" if candidate["is_verified"] else ""
    name = html.escape(candidate["name"] or "")
    age = candidate["age"]

    src_lang = candidate["lang"] or "ru"
    raw_bio = (candidate["bio"] or "").strip()

    if not is_own and src_lang != viewer_lang and raw_bio:
        bio_txt = await translate_text(raw_bio, src_lang, viewer_lang)
    else:
        bio_txt = raw_bio

    if candidate["has_geo"] and (candidate["country"] or candidate["city"]):
        c_label = country_label(candidate["country_code"], viewer_lang) if candidate["country_code"] else (candidate["country"] or "")
        city_txt = candidate["city"] or ""
        if city_txt and not is_own and src_lang != viewer_lang:
            city_txt = await translate_text(city_txt, src_lang, viewer_lang)
        loc = f"📍 {html.escape(c_label)}" + (f", {html.escape(city_txt)}" if city_txt else "")
    else:
        loc = "📍 Неизвестно" if viewer_lang == "ru" else "📍 Unknown"

    lines = [f"<b>{badge}{name}, {age}{verified}</b>", loc]
    if bio_txt:
        lines.append(f"\n{html.escape(bio_txt)}")
    lines.append(f"\n{online_status_str(candidate, viewer_lang)}")
    return "\n".join(lines)


async def send_main_menu(message: Message, user) -> None:
    lang = user["lang"]
    await message.answer(
        t(lang, "main_menu_title"),
        reply_markup=kb.main_menu_kb(lang, user["user_id"], user["role"]),
    )


async def continue_onboarding(message: Message, user) -> None:
    lang = user["lang"]
    step = user["reg_step"]
    if step == "lang":
        await message.answer(t("ru", "choose_lang"), reply_markup=kb.lang_kb())
    elif step == "rules":
        await message.answer(t(lang, "rules_text"), parse_mode="HTML", reply_markup=kb.rules_kb(lang))
    elif step == "name":
        await message.answer(t(lang, "ask_name"), reply_markup=ReplyKeyboardRemove())
    elif step == "age":
        await message.answer(t(lang, "ask_age"), reply_markup=ReplyKeyboardRemove())
    elif step == "gender":
        await message.answer(t(lang, "ask_gender"), reply_markup=kb.gender_kb(lang))
    elif step == "target_gender":
        await message.answer(t(lang, "ask_target_gender"), reply_markup=kb.target_gender_kb(lang))
    elif step == "photo":
        await message.answer(t(lang, "ask_photo"), reply_markup=ReplyKeyboardRemove())
    elif step == "verify_video":
        await message.answer(t(lang, "ask_verify_video"), parse_mode="HTML", reply_markup=ReplyKeyboardRemove())
    elif step in ("bio", "interests"):
        await message.answer(t(lang, "ask_bio"), reply_markup=kb.skip_kb(lang))
    elif step == "geo":
        await message.answer(t(lang, "ask_geo"), reply_markup=kb.geo_kb(lang))
    elif step == "username":
        await message.answer(t(lang, "username_missing"), parse_mode="HTML", reply_markup=kb.check_username_kb(lang))
    else:
        await send_main_menu(message, user)


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    parts = (message.text or "").split(maxsplit=1)
    ref_arg = parts[1].strip() if len(parts) > 1 else None
    user = await db.ensure_user(message.from_user.id, message.from_user.username, ref_arg)
    if user["reg_step"] != "completed":
        await continue_onboarding(message, user)
    else:
        await send_main_menu(message, user)


# --- Смена языка в любой момент ---
@router.message(F.text.in_(list(LANG_NAMES.values())))
async def select_language(message: Message, state: FSMContext) -> None:
    chosen = "ru"
    for code, label in LANG_NAMES.items():
        if message.text.strip() == label:
            chosen = code
            break
    user = await db.ensure_user(message.from_user.id, message.from_user.username)
    next_step = "rules" if user["reg_step"] == "lang" else user["reg_step"]
    await db.update_user(user["user_id"], lang=chosen, reg_step=next_step)
    user = await db.get_user(user["user_id"])
    if user["reg_step"] != "completed":
        await continue_onboarding(message, user)
    else:
        await send_main_menu(message, user)


@router.message(F.func(lambda m: m.text and match_btn(m.text, "btn_lang")))
async def open_lang_menu(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(t("ru", "choose_lang"), reply_markup=kb.lang_kb())


# --- Редактирование профиля ---
@router.message(EditProfileFSM.photo)
async def edit_photo_step(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"]
    if message.text and match_btn(message.text, "btn_cancel"):
        await state.clear()
        return await open_my_profile(message)
    if not message.photo:
        return await message.answer(t(lang, "ask_photo"), reply_markup=kb.cancel_kb(lang))
    photo = message.photo[-1]
    if not await db.is_media_unique(photo.file_unique_id, user["user_id"]):
        return await message.answer(t(lang, "photo_duplicate"), reply_markup=kb.cancel_kb(lang))
    await db.update_user(user["user_id"], photo_id=photo.file_id, media_unique_id=photo.file_unique_id)
    await state.clear()
    await open_my_profile(message)


@router.message(EditProfileFSM.bio)
async def edit_bio_step(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"]
    if message.text and match_btn(message.text, "btn_cancel"):
        await state.clear()
        return await open_my_profile(message)
    if not message.text:
        return await message.answer(t(lang, "ask_bio"), reply_markup=kb.skip_cancel_kb(lang))
    if match_btn(message.text, "btn_skip"):
        await db.update_user(user["user_id"], bio="", interests="")
        await state.clear()
        return await open_my_profile(message)
    txt = message.text.strip()
    if len(txt) > 400:
        return await message.answer(t(lang, "bio_too_long", count=len(txt)), reply_markup=kb.skip_cancel_kb(lang))
    await db.update_user(user["user_id"], bio=txt, interests="")
    await state.clear()
    await open_my_profile(message)


@router.message(EditProfileFSM.geo)
async def edit_geo_step(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"]
    if message.text and match_btn(message.text, "btn_cancel"):
        await state.clear()
        return await open_my_profile(message)
    if message.text and match_btn(message.text, "btn_skip"):
        await db.update_user(user["user_id"], has_geo=False, country_code=None, country=None, city=None)
        await state.clear()
        await message.answer(t(lang, "geo_updated"))
        return await open_my_profile(message)
    if message.location:
        geo = await reverse_geocode(message.location.latitude, message.location.longitude)
        if not geo:
            return await message.answer(t(lang, "geo_failed"), reply_markup=kb.skip_cancel_kb(lang))
        cc, country_name, city_name = geo
        await db.update_user(user["user_id"], has_geo=True, country_code=cc, country=country_name, city=city_name)
        await state.clear()
        await message.answer(t(lang, "geo_updated"))
        return await open_my_profile(message)
    if message.text:
        cc, c_name, city_manual = parse_manual_location(message.text)
        await db.update_user(user["user_id"], has_geo=True, country_code=cc, country=c_name, city=city_manual)
        await state.clear()
        await message.answer(t(lang, "geo_updated"))
        return await open_my_profile(message)


@router.message(EditProfileFSM.vip_country)
async def edit_vip_country_step(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"]
    if message.text and match_btn(message.text, "btn_cancel"):
        await state.clear()
        return await open_my_profile(message)
    selected_code = None
    for code in ("RU", "UZ", "KZ", "KG", "TM", "AZ", "ALL"):
        if message.text and message.text.strip() == country_label(code, lang):
            selected_code = code
            break
    if not selected_code:
        return await message.answer(t(lang, "btn_vip_country"), reply_markup=kb.vip_countries_kb(lang))
    await db.update_user(user["user_id"], vip_filter_country=selected_code)
    await state.clear()
    await open_my_profile(message)


# --- Пошаговый онбординг, сохраняемый в Neon ---
@router.message(F.func(lambda m: m.from_user is not None))
async def check_onboarding_gate(message: Message, state: FSMContext, db_user=None):
    user = db_user or await db.get_user(message.from_user.id)
    if not user:
        user = await db.ensure_user(message.from_user.id, message.from_user.username)
    if user["reg_step"] == "completed":
        if not message.from_user.username:
            await message.answer(
                t(user["lang"], "username_missing"),
                parse_mode="HTML",
                reply_markup=kb.check_username_kb(user["lang"]),
            )
            return
        return await handle_main_commands(message, state, user)

    lang = user["lang"]
    step = user["reg_step"]

    if step == "lang":
        return await message.answer(t("ru", "choose_lang"), reply_markup=kb.lang_kb())

    if step == "rules":
        if message.text and match_btn(message.text, "btn_accept_rules"):
            await db.update_user(user["user_id"], rules_accepted=True, reg_step="name")
            return await message.answer(t(lang, "ask_name"), reply_markup=ReplyKeyboardRemove())
        return await message.answer(t(lang, "rules_text"), parse_mode="HTML", reply_markup=kb.rules_kb(lang))

    if step == "name":
        if not message.text or not (2 <= len(message.text.strip()) <= 30):
            return await message.answer(t(lang, "ask_name"), reply_markup=ReplyKeyboardRemove())
        await db.update_user(user["user_id"], name=message.text.strip(), reg_step="age")
        return await message.answer(t(lang, "ask_age"), reply_markup=ReplyKeyboardRemove())

    if step == "age":
        if not message.text or not message.text.strip().isdigit():
            return await message.answer(t(lang, "bad_age"), reply_markup=ReplyKeyboardRemove())
        age = int(message.text.strip())
        if not (12 <= age <= 35):
            return await message.answer(t(lang, "bad_age"), reply_markup=ReplyKeyboardRemove())
        await db.update_user(user["user_id"], age=age, reg_step="gender")
        return await message.answer(t(lang, "ask_gender"), reply_markup=kb.gender_kb(lang))

    if step == "gender":
        if message.text and match_btn(message.text, "btn_male"):
            g = "M"
        elif message.text and match_btn(message.text, "btn_female"):
            g = "F"
        else:
            return await message.answer(t(lang, "ask_gender"), reply_markup=kb.gender_kb(lang))
        await db.update_user(user["user_id"], gender=g, reg_step="target_gender")
        return await message.answer(t(lang, "ask_target_gender"), reply_markup=kb.target_gender_kb(lang))

    if step == "target_gender":
        if message.text and match_btn(message.text, "btn_target_male"):
            tg = "M"
        elif message.text and match_btn(message.text, "btn_target_female"):
            tg = "F"
        elif message.text and match_btn(message.text, "btn_target_all"):
            tg = "ALL"
        else:
            return await message.answer(t(lang, "ask_target_gender"), reply_markup=kb.target_gender_kb(lang))
        await db.update_user(user["user_id"], target_gender=tg, reg_step="photo")
        return await message.answer(t(lang, "ask_photo"), reply_markup=ReplyKeyboardRemove())

    if step == "photo":
        if not message.photo:
            return await message.answer(t(lang, "ask_photo"), reply_markup=ReplyKeyboardRemove())
        photo = message.photo[-1]
        if not await db.is_media_unique(photo.file_unique_id, user["user_id"]):
            return await message.answer(t(lang, "photo_duplicate"), reply_markup=ReplyKeyboardRemove())
        await db.update_user(
            user["user_id"],
            photo_id=photo.file_id,
            media_unique_id=photo.file_unique_id,
            reg_step="verify_video",
        )
        return await message.answer(t(lang, "ask_verify_video"), parse_mode="HTML", reply_markup=ReplyKeyboardRemove())

    if step == "verify_video":
        if not message.video_note or message.forward_origin is not None:
            return await message.answer(t(lang, "bad_verify_video"), parse_mode="HTML", reply_markup=ReplyKeyboardRemove())
        await db.update_user(
            user["user_id"],
            verify_video_id=message.video_note.file_id,
            verify_pending=True,
            reg_step="bio",
        )
        await message.answer(t(lang, "verify_queued"))
        return await message.answer(t(lang, "ask_bio"), reply_markup=kb.skip_kb(lang))

    if step in ("bio", "interests"):
        if not message.text:
            return await message.answer(t(lang, "ask_bio"), reply_markup=kb.skip_kb(lang))
        if match_btn(message.text, "btn_skip"):
            bio_val = ""
        else:
            txt = message.text.strip()
            if len(txt) > 400:
                return await message.answer(t(lang, "bio_too_long", count=len(txt)), reply_markup=kb.skip_kb(lang))
            bio_val = txt
        await db.update_user(user["user_id"], bio=bio_val, interests="", reg_step="geo")
        return await message.answer(t(lang, "ask_geo"), reply_markup=kb.geo_kb(lang))

    if step == "geo":
        if message.text and match_btn(message.text, "btn_skip"):
            await db.update_user(user["user_id"], has_geo=False, country_code=None, country=None, city=None, reg_step="username")
        elif message.location:
            geo = await reverse_geocode(message.location.latitude, message.location.longitude)
            if not geo:
                return await message.answer(t(lang, "geo_failed"), reply_markup=kb.skip_kb(lang))
            cc, c_name, city_name = geo
            await db.update_user(
                user["user_id"], has_geo=True, country_code=cc, country=c_name, city=city_name, reg_step="username"
            )
        elif message.text:
            cc, c_name, city_manual = parse_manual_location(message.text)
            await db.update_user(
                user["user_id"], has_geo=True, country_code=cc, country=c_name, city=city_manual, reg_step="username"
            )
        else:
            return await message.answer(t(lang, "ask_geo"), reply_markup=kb.geo_kb(lang))

        user = await db.get_user(user["user_id"])
        if not message.from_user.username:
            return await message.answer(
                t(lang, "username_missing"), parse_mode="HTML", reply_markup=kb.check_username_kb(lang)
            )
        await finish_registration(message, user)
        return

    if step == "username":
        if not message.from_user.username:
            return await message.answer(
                t(lang, "username_missing"), parse_mode="HTML", reply_markup=kb.check_username_kb(lang)
            )
        await finish_registration(message, user)


async def finish_registration(message: Message, user) -> None:
    await db.update_user(user["user_id"], reg_step="completed", is_active=True, username=message.from_user.username)
    reward = await db.process_referral_completion(user["user_id"])
    if reward:
        try:
            await message.bot.send_message(
                reward["inviter_id"],
                t(reward["lang"], "ref_reward", count=reward["count"], days=reward["days"]),
            )
        except Exception:
            pass
    user = await db.get_user(user["user_id"])
    await message.answer(t(user["lang"], "reg_done"))
    await send_main_menu(message, user)


# --- Основные разделы, Лента, Мой профиль, Помощь ---
async def open_my_profile(message: Message) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"]
    card = await format_profile_card(user, lang, is_own=True)
    status_line = "\n▶️ Активна" if user["is_active"] else "\n⏸ На паузе"
    await message.answer_photo(
        photo=user["photo_id"],
        caption=card + status_line,
        parse_mode="HTML",
        reply_markup=kb.profile_edit_kb(lang, db.is_vip_record(user)),
    )


async def show_next_feed_card(message: Message, state: FSMContext, user) -> None:
    lang = user["lang"]
    is_vip = db.is_vip_record(user)

    today = date.today()
    views_today = user["daily_views"] if user["daily_views_date"] == today else 0
    if not is_vip:
        limit = 10 if user["gender"] == "M" else 25
        if views_today >= limit:
            await state.clear()
            await message.answer(
                t(lang, "daily_limit_reached"),
                reply_markup=kb.main_menu_kb(lang, user["user_id"], user["role"]),
            )
            return

    candidate = await matchmaking.find_next_candidate(user)
    if not candidate:
        await state.clear()
        await message.answer(
            t(lang, "feed_empty"),
            reply_markup=kb.main_menu_kb(lang, user["user_id"], user["role"]),
        )
        return

    await db.update_user(user["user_id"], daily_views=views_today + 1, daily_views_date=today)
    await db.pool.execute(
        """
        INSERT INTO likes_views (viewer_id, target_id, action, viewed_at)
        VALUES ($1, $2, 'view', NOW())
        ON CONFLICT (viewer_id, target_id) DO UPDATE SET viewed_at = NOW()
        """,
        user["user_id"], candidate["user_id"],
    )

    data = await state.get_data()
    prev_id = data.get("current_target_id")
    await state.update_data(current_target_id=candidate["user_id"], prev_target_id=prev_id)

    card = await format_profile_card(candidate, lang, is_own=False)
    await message.answer_photo(
        photo=candidate["photo_id"],
        caption=card,
        parse_mode="HTML",
        reply_markup=kb.feed_kb(lang, is_vip),
    )


async def handle_main_commands(message: Message, state: FSMContext, user) -> None:
    lang = user["lang"]
    txt = (message.text or "").strip()
    is_vip = db.is_vip_record(user)
    cur_state = await state.get_state()

    if cur_state in (FeedFSM.superlike.state, FeedFSM.report.state) and match_btn(txt, "btn_cancel"):
        await state.set_state(None)
        return await show_next_feed_card(message, state, user)

    if cur_state == FeedFSM.superlike.state:
        data = await state.get_data()
        target_id = data.get("current_target_id")
        if not target_id:
            await state.clear()
            return await send_main_menu(message, user)
        msg_text = message.text.strip()[:300] if message.text else None
        voice_id = message.voice.file_id if (message.voice and is_vip) else None
        vnote_id = message.video_note.file_id if (message.video_note and is_vip) else None
        if not (msg_text or voice_id or vnote_id):
            return await message.answer(t(lang, "vip_only"), reply_markup=kb.icebreaker_kb(lang))
        await state.set_state(None)
        await apply_like_action(message, state, user, target_id, "superlike", msg_text, voice_id, vnote_id)
        return

    if cur_state == FeedFSM.report.state:
        data = await state.get_data()
        target_id = data.get("current_target_id")
        if target_id and txt:
            await db.pool.execute(
                """
                INSERT INTO reports (reporter_id, reported_id, reason)
                VALUES ($1, $2, $3) ON CONFLICT DO NOTHING
                """,
                user["user_id"], target_id, txt[:300],
            )
            cnt = await db.pool.fetchval(
                "SELECT COUNT(*) FROM reports WHERE reported_id = $1 AND status = 'pending'", target_id
            )
            if cnt >= 3:
                await db.update_user(target_id, is_active=False)
                if config.ADMIN_ID:
                    try:
                        await message.bot.send_message(
                            config.ADMIN_ID,
                            f"🚨 <b>Авто-карантин:</b> анкета <code>{target_id}</code> скрыта после 3 жалоб!",
                            parse_mode="HTML",
                        )
                    except Exception:
                        pass
            await message.answer(t(lang, "report_sent"))
        await state.set_state(None)
        return await show_next_feed_card(message, state, user)

    if match_btn(txt, "btn_m1") or txt == "1":
        if not user["is_active"]:
            await db.update_user(user["user_id"], is_active=True)
        return await show_next_feed_card(message, state, user)

    if match_btn(txt, "btn_m2") or txt == "2":
        await state.clear()
        return await open_my_profile(message)

    if match_btn(txt, "btn_m3") or txt == "3":
        if not is_vip:
            return await message.answer(t(lang, "vip_only"), reply_markup=kb.main_menu_kb(lang, user["user_id"], user["role"]))
        webapp_url = f"{config.WEBAPP_URL}/webapp"
        return await message.answer(
            t(lang, "likes_open_webapp"),
            reply_markup=kb.webapp_inline(t(lang, "btn_open_webapp"), webapp_url),
        )

    if match_btn(txt, "btn_m5") or txt == "5":
        return await message.answer(
            t(lang, "help_text"),
            parse_mode="HTML",
            reply_markup=kb.main_menu_kb(lang, user["user_id"], user["role"]),
        )

    if match_btn(txt, "btn_stop_feed") or match_btn(txt, "btn_back"):
        await state.clear()
        return await send_main_menu(message, user)

    if match_btn(txt, "btn_edit_photo"):
        await state.set_state(EditProfileFSM.photo)
        return await message.answer(t(lang, "ask_photo"), reply_markup=kb.cancel_kb(lang))

    if match_btn(txt, "btn_edit_bio"):
        await state.set_state(EditProfileFSM.bio)
        return await message.answer(t(lang, "ask_bio"), reply_markup=kb.skip_cancel_kb(lang))

    if match_btn(txt, "btn_edit_geo"):
        await state.set_state(EditProfileFSM.geo)
        return await message.answer(t(lang, "ask_geo"), reply_markup=kb.geo_kb(lang, with_cancel=True))

    if match_btn(txt, "btn_toggle_pause"):
        new_active = not user["is_active"]
        await db.update_user(user["user_id"], is_active=new_active)
        await message.answer(t(lang, "profile_resumed" if new_active else "profile_paused"))
        return await open_my_profile(message)

    if match_btn(txt, "btn_vip_country"):
        if not is_vip:
            return await message.answer(t(lang, "vip_only"))
        await state.set_state(EditProfileFSM.vip_country)
        return await message.answer(t(lang, "btn_vip_country"), reply_markup=kb.vip_countries_kb(lang))

    data = await state.get_data()
    target_id = data.get("current_target_id")

    if txt == "❤️" and target_id:
        return await apply_like_action(message, state, user, target_id, "like", None, None, None)

    if txt == "💌" and target_id:
        await state.set_state(FeedFSM.superlike)
        return await message.answer(t(lang, "superlike_prompt"), reply_markup=kb.icebreaker_kb(lang))

    if txt == "👎" and target_id:
        await db.pool.execute(
            """
            INSERT INTO likes_views (viewer_id, target_id, action, viewed_at)
            VALUES ($1, $2, 'skip', NOW())
            ON CONFLICT (viewer_id, target_id) DO UPDATE SET action = 'skip', viewed_at = NOW()
            """,
            user["user_id"], target_id,
        )
        return await show_next_feed_card(message, state, user)

    if txt == "↩️":
        if not is_vip:
            return await message.answer(t(lang, "vip_only"), reply_markup=kb.feed_kb(lang, False))
        prev_id = data.get("prev_target_id")
        if prev_id:
            cand = await db.get_user(prev_id)
            if cand:
                await state.update_data(current_target_id=prev_id, prev_target_id=None)
                card = await format_profile_card(cand, lang, is_own=False)
                return await message.answer_photo(
                    photo=cand["photo_id"], caption=card, parse_mode="HTML", reply_markup=kb.feed_kb(lang, True)
                )
        return await show_next_feed_card(message, state, user)

    if txt == "⚠️" and target_id:
        await state.set_state(FeedFSM.report)
        return await message.answer(t(lang, "report_prompt"), reply_markup=kb.cancel_kb(lang))

    await send_main_menu(message, user)


async def apply_like_action(
    message: Message,
    state: FSMContext,
    user,
    target_id: int,
    action: str,
    msg_text: Optional[str],
    voice_id: Optional[str],
    vnote_id: Optional[str],
) -> None:
    lang = user["lang"]
    await db.pool.execute(
        """
        INSERT INTO likes_views (viewer_id, target_id, action, message_text, voice_file_id, video_note_file_id, viewed_at)
        VALUES ($1, $2, $3, $4, $5, $6, NOW())
        ON CONFLICT (viewer_id, target_id) DO UPDATE SET
            action = EXCLUDED.action,
            message_text = EXCLUDED.message_text,
            voice_file_id = EXCLUDED.voice_file_id,
            video_note_file_id = EXCLUDED.video_note_file_id,
            viewed_at = NOW()
        """,
        user["user_id"], target_id, action, msg_text, voice_id, vnote_id,
    )

    if action == "superlike":
        await message.answer(t(lang, "superlike_sent"))

    mutual = await db.pool.fetchrow(
        "SELECT 1 FROM likes_views WHERE viewer_id = $1 AND target_id = $2 AND action IN ('like', 'superlike', 'matched')",
        target_id, user["user_id"],
    )
    target = await db.get_user(target_id)
    if mutual and target:
        await db.pool.execute(
            "UPDATE likes_views SET action = 'matched' WHERE (viewer_id = $1 AND target_id = $2) OR (viewer_id = $2 AND target_id = $1)",
            user["user_id"], target_id,
        )
        if target["username"]:
            await message.answer(
                t(lang, "match_msg", name=html.escape(target["name"]), age=target["age"]),
                parse_mode="HTML",
                reply_markup=kb.dm_url_inline(t(lang, "btn_write_dm"), target["username"]),
            )
        if user["username"]:
            try:
                await message.bot.send_message(
                    target_id,
                    t(target["lang"], "match_msg", name=html.escape(user["name"]), age=user["age"]),
                    parse_mode="HTML",
                    reply_markup=kb.dm_url_inline(t(target["lang"], "btn_write_dm"), user["username"]),
                )
            except Exception:
                pass
    elif target:
        try:
            key = "new_superlike_notify" if action == "superlike" else "new_like_notify"
            await message.bot.send_message(target_id, t(target["lang"], key))
        except Exception:
            pass

    await show_next_feed_card(message, state, user)
