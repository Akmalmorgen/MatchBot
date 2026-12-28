import html
import logging
from datetime import datetime, timezone
from typing import Optional, Tuple
import aiohttp
from aiogram import Router, F
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import Message, ReplyKeyboardRemove

import config
import db
import keyboards as kb
from locales import (
    t,
    match_btn,
    LANG_NAMES,
    COUNTRY_LABELS,
    country_label,
    translate_text,
)

router = Router()

DAILY_FREE_VIEWS = 30

CITY_TO_COUNTRY = {
    "ташкент": "UZ", "tashkent": "UZ", "янгиюль": "UZ", "yangiyul": "UZ",
    "самарканд": "UZ", "samarkand": "UZ", "бухара": "UZ", "bukhara": "UZ",
    "андижан": "UZ", "фергана": "UZ", "наманган": "UZ", "нукус": "UZ",
    "москва": "RU", "moscow": "RU", "санкт-петербург": "RU", "питер": "RU",
    "казань": "RU", "екатеринбург": "RU", "новосибирск": "RU", "краснодар": "RU",
    "алматы": "KZ", "almaty": "KZ", "астана": "KZ", "astana": "KZ", "шымкент": "KZ",
    "бишкек": "KG", "bishkek": "KG", "ош": "KG",
    "ашхабад": "TM", "ashgabat": "TM",
    "баку": "AZ", "baku": "AZ", "гянджа": "AZ",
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


class FeedFSM(StatesGroup):
    browsing = State()
    superlike_msg = State()
    report_reason = State()


class EditProfileFSM(StatesGroup):
    menu = State()
    photo = State()
    bio = State()
    geo = State()
    vip_country = State()
    change_lang = State()


def detect_country_by_city(city: str) -> Optional[str]:
    low = city.strip().lower()
    for key, code in CITY_TO_COUNTRY.items():
        if key in low:
            return code
    return None


async def reverse_geocode(lat: float, lon: float) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    url = f"https://nominatim.openstreetmap.org/reverse?format=json&lat={lat}&lon={lon}&accept-language=ru"
    headers = {"User-Agent": "MatchBotTelegram/1.0"}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=6)) as resp:
                if resp.status != 200:
                    return None, None, None
                data = await resp.json()
                addr = data.get("address", {})
                cc = (addr.get("country_code") or "").upper() or None
                country = addr.get("country")
                city = (
                    addr.get("city")
                    or addr.get("town")
                    or addr.get("village")
                    or addr.get("municipality")
                    or addr.get("state")
                )
                return cc, country, city
    except Exception as e:
        logging.warning("Reverse geocode error: %s", e)
        return None, None, None


def format_online_status(user, lang: str) -> str:
    last_active = user["last_active_at"]
    if not last_active:
        return t(lang, "online_recent")
    diff = (datetime.now(timezone.utc) - last_active).total_seconds()
    if diff <= 300:
        return t(lang, "online_now")
    if diff <= 86400:
        return t(lang, "online_today")
    return t(lang, "online_recent")


def format_profile_caption(
    viewer_lang: str,
    target,
    show_status: bool = True,
    translated_bio: Optional[str] = None,
) -> str:
    badges = []
    if target["is_verified"]:
        badges.append("☑️")
    if db.is_vip_record(target):
        badges.append("👑" if target["gender"] == "F" else "💎")
    badge_str = (" " + "".join(badges)) if badges else ""

    name = html.escape(target["name"] or "Без имени")
    age = target["age"] or ""
    lines = [f"<b>{name}, {age}</b>{badge_str}"]

    loc_parts = []
    if target["country_code"]:
        loc_parts.append(country_label(target["country_code"], viewer_lang))
    if target["city"]:
        loc_parts.append(html.escape(target["city"]))
    if loc_parts:
        lines.append("📍 " + ", ".join(loc_parts))

    bio_text = translated_bio if translated_bio is not None else (target["bio"] or "")
    if bio_text.strip():
        lines.append(f"\n{html.escape(bio_text.strip())}")

    if show_status:
        lines.append(f"\n{format_online_status(target, viewer_lang)}")

    return "\n".join(lines)


async def send_reg_step(message: Message, state: FSMContext, user) -> None:
    lang = user["lang"] or "ru"
    step = user["reg_step"]

    if step == "lang":
        await state.set_state(RegFSM.lang)
        await message.answer(t(lang, "choose_lang"), reply_markup=kb.lang_kb())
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
    uname = message.from_user.username
    if not uname:
        await db.update_user(user["user_id"], reg_step="username_check")
        await state.set_state(RegFSM.username_check)
        await message.answer(t(lang, "username_missing"), reply_markup=kb.check_username_kb(lang))
        return

    await db.update_user(
        user["user_id"],
        username=uname,
        reg_step="completed",
        is_active=True,
    )
    reward = await db.process_referral_completion(user["user_id"])
    if reward:
        try:
            await message.bot.send_message(
                reward["inviter_id"],
                t(reward["lang"], "ref_reward", count=reward["count"], days=reward["days"]),
            )
        except Exception:
            pass

    await state.clear()
    updated = await db.get_user(user["user_id"])
    await message.answer(t(lang, "reg_done"))
    await message.answer(
        t(lang, "main_menu_title"),
        reply_markup=kb.main_menu_kb(lang, updated["user_id"], updated["role"]),
    )


async def open_my_profile(message: Message) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    lang = user["lang"] or "ru"
    is_vip = db.is_vip_record(user)
    caption = format_profile_caption(lang, user, show_status=True)
    if not user["is_active"]:
        caption += f"\n\n{t(lang, 'profile_paused')}"

    if user["photo_id"]:
        await message.answer_photo(
            user["photo_id"],
            caption=caption,
            reply_markup=kb.profile_kb(lang, is_vip),
        )
    else:
        await message.answer(caption, reply_markup=kb.profile_kb(lang, is_vip))


async def fetch_next_candidate(viewer):
    vid = viewer["user_id"]
    v_age = viewer["age"] or 18
    min_age, max_age = (12, 17) if v_age <= 17 else (18, 35)
    v_gender = viewer["gender"] or "M"
    t_gender = viewer["target_gender"] or "ALL"
    is_vip = db.is_vip_record(viewer)

    conditions = [
        "u.user_id != $1",
        "u.reg_step = 'completed'",
        "u.is_active = TRUE",
        "u.is_banned = FALSE",
        "u.age BETWEEN $2 AND $3",
        "(u.target_gender = 'ALL' OR u.target_gender = $4)",
        "NOT EXISTS (SELECT 1 FROM likes_views lv WHERE lv.viewer_id = $1 AND lv.target_id = u.user_id)",
    ]
    params = [vid, min_age, max_age, v_gender]

    if t_gender in ("M", "F"):
        params.append(t_gender)
        conditions.append(f"u.gender = ${len(params)}")

    if is_vip and viewer["vip_filter_country"] and viewer["vip_filter_country"] != "ALL":
        params.append(viewer["vip_filter_country"])
        conditions.append(f"u.country_code = ${len(params)}")
    elif not is_vip and viewer["country_code"]:
        params.append(viewer["country_code"])
        conditions.append(f"(u.country_code = ${len(params)} OR u.country_code IS NULL)")

    city_val = viewer["city"] or ""
    params.append(city_val)
    city_idx = len(params)

    where_sql = " AND ".join(conditions)
    query = f"""
        SELECT u.*
        FROM users u
        WHERE {where_sql}
        ORDER BY
            CASE WHEN LOWER(COALESCE(u.city, '')) = LOWER(${city_idx}) AND ${city_idx} != '' THEN 0 ELSE 1 END,
            CASE WHEN u.is_lifetime_vip = TRUE OR u.vip_until > NOW() THEN 0 ELSE 1 END,
            u.last_active_at DESC
        LIMIT 1
    """
    return await db.pool.fetchrow(query, *params)


async def show_next_feed_card(message: Message, state: FSMContext, user=None) -> None:
    viewer = user or await db.get_user(message.from_user.id)
    if not viewer:
        return
    lang = viewer["lang"] or "ru"
    is_vip = db.is_vip_record(viewer)

    if not is_vip:
        today = datetime.now(timezone.utc).date()
        views = viewer["daily_views"] if viewer["daily_views_date"] == today else 0
        if views >= DAILY_FREE_VIEWS:
            await state.clear()
            await message.answer(
                t(lang, "daily_limit_reached"),
                reply_markup=kb.main_menu_kb(lang, viewer["user_id"], viewer["role"]),
            )
            return

    candidate = await fetch_next_candidate(viewer)
    if not candidate:
        await state.clear()
        await message.answer(
            t(lang, "feed_empty"),
            reply_markup=kb.main_menu_kb(lang, viewer["user_id"], viewer["role"]),
        )
        return

    if not is_vip:
        today = datetime.now(timezone.utc).date()
        new_views = (viewer["daily_views"] + 1) if viewer["daily_views_date"] == today else 1
        await db.update_user(viewer["user_id"], daily_views=new_views, daily_views_date=today)

    translated_bio = None
    if candidate["bio"] and candidate["lang"] != lang:
        translated_bio = await translate_text(candidate["bio"], candidate["lang"], lang)

    caption = format_profile_caption(lang, candidate, show_status=True, translated_bio=translated_bio)
    await state.set_state(FeedFSM.browsing)
    await state.update_data(current_target_id=candidate["user_id"])

    if candidate["photo_id"]:
        await message.answer_photo(
            candidate["photo_id"],
            caption=caption,
            reply_markup=kb.feed_kb(lang, is_vip),
        )
    else:
        await message.answer(caption, reply_markup=kb.feed_kb(lang, is_vip))


async def handle_mutual_or_notify(message: Message, viewer, target, is_superlike: bool = False) -> None:
    vid = viewer["user_id"]
    tid = target["user_id"]
    reverse = await db.pool.fetchrow(
        "SELECT action FROM likes_views WHERE viewer_id = $1 AND target_id = $2",
        tid, vid,
    )
    v_lang = viewer["lang"] or "ru"
    t_lang = target["lang"] or "ru"

    if reverse and reverse["action"] in ("like", "superlike", "matched"):
        await db.pool.execute(
            "UPDATE likes_views SET action = 'matched' WHERE (viewer_id = $1 AND target_id = $2) OR (viewer_id = $2 AND target_id = $1)",
            vid, tid,
        )
        await message.answer(
            t(v_lang, "match_msg", name=html.escape(target["name"] or ""), age=target["age"]),
            reply_markup=kb.write_dm_inline_kb(v_lang, target["username"], tid),
        )
        try:
            await message.bot.send_message(
                tid,
                t(t_lang, "match_msg", name=html.escape(viewer["name"] or ""), age=viewer["age"]),
                reply_markup=kb.write_dm_inline_kb(t_lang, viewer["username"], vid),
            )
        except Exception:
            pass
    else:
        notify_key = "new_superlike_notify" if is_superlike else "new_like_notify"
        try:
            await message.bot.send_message(tid, t(t_lang, notify_key))
        except Exception:
            pass


# --- /start ---
@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    parts = (message.text or "").split(maxsplit=1)
    ref_arg = parts[1].strip() if len(parts) > 1 else None
    user = await db.ensure_user(message.from_user.id, message.from_user.username, ref_code_arg=ref_arg)

    if user["reg_step"] != "completed":
        return await send_reg_step(message, state, user)

    lang = user["lang"] or "ru"
    await message.answer(
        t(lang, "main_menu_title"),
        reply_markup=kb.main_menu_kb(lang, user["user_id"], user["role"]),
    )


# --- Онбординг ---
@router.message(RegFSM.lang)
async def reg_lang(message: Message, state: FSMContext) -> None:
    txt = (message.text or "").strip()
    chosen = next((code for code, label in LANG_NAMES.items() if label == txt), None)
    if not chosen:
        return await message.answer(t("ru", "choose_lang"), reply_markup=kb.lang_kb())
    await db.update_user(message.from_user.id, lang=chosen, reg_step="rules")
    await state.set_state(RegFSM.rules)
    await message.answer(t(chosen, "rules_text"), reply_markup=kb.rules_kb(chosen))


@router.message(RegFSM.rules)
async def reg_rules(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    if not match_btn(message.text or "", "btn_accept_rules"):
        return await message.answer(t(lang, "rules_text"), reply_markup=kb.rules_kb(lang))
    await db.update_user(user["user_id"], rules_accepted=True, reg_step="name")
    await state.set_state(RegFSM.name)
    await message.answer(t(lang, "ask_name"), reply_markup=ReplyKeyboardRemove())


@router.message(RegFSM.name)
async def reg_name(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    name = (message.text or "").strip()
    if len(name) < 2 or len(name) > 30:
        return await message.answer(t(lang, "ask_name"))
    await db.update_user(user["user_id"], name=name, reg_step="age")
    await state.set_state(RegFSM.age)
    await message.answer(t(lang, "ask_age"))


@router.message(RegFSM.age)
async def reg_age(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    raw = (message.text or "").strip()
    if not raw.isdigit() or not (12 <= int(raw) <= 35):
        return await message.answer(t(lang, "bad_age"))
    await db.update_user(user["user_id"], age=int(raw), reg_step="gender")
    await state.set_state(RegFSM.gender)
    await message.answer(t(lang, "ask_gender"), reply_markup=kb.gender_kb(lang))


@router.message(RegFSM.gender)
async def reg_gender(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    txt = message.text or ""
    if match_btn(txt, "btn_male"):
        g = "M"
    elif match_btn(txt, "btn_female"):
        g = "F"
    else:
        return await message.answer(t(lang, "ask_gender"), reply_markup=kb.gender_kb(lang))
    await db.update_user(user["user_id"], gender=g, reg_step="target_gender")
    await state.set_state(RegFSM.target_gender)
    await message.answer(t(lang, "ask_target_gender"), reply_markup=kb.target_gender_kb(lang))


@router.message(RegFSM.target_gender)
async def reg_target_gender(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    txt = message.text or ""
    if match_btn(txt, "btn_target_male"):
        tg = "M"
    elif match_btn(txt, "btn_target_female"):
        tg = "F"
    elif match_btn(txt, "btn_target_all"):
        tg = "ALL"
    else:
        return await message.answer(t(lang, "ask_target_gender"), reply_markup=kb.target_gender_kb(lang))
    await db.update_user(user["user_id"], target_gender=tg, reg_step="photo")
    await state.set_state(RegFSM.photo)
    await message.answer(t(lang, "ask_photo"), reply_markup=ReplyKeyboardRemove())


@router.message(RegFSM.photo)
async def reg_photo(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    if not message.photo:
        return await message.answer(t(lang, "ask_photo"))
    ph = message.photo[-1]
    if not await db.is_media_unique(ph.file_unique_id, user["user_id"]):
        return await message.answer(t(lang, "photo_duplicate"))
    await db.update_user(
        user["user_id"],
        photo_id=ph.file_id,
        media_unique_id=ph.file_unique_id,
        reg_step="verify_video",
    )
    await state.set_state(RegFSM.verify_video)
    await message.answer(t(lang, "ask_verify_video"))


@router.message(RegFSM.verify_video)
async def reg_verify_video(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    if not message.video_note or message.forward_origin is not None:
        return await message.answer(t(lang, "bad_verify_video"))
    await db.update_user(
        user["user_id"],
        verify_video_id=message.video_note.file_id,
        verify_pending=True,
        reg_step="bio",
    )
    await state.set_state(RegFSM.bio)
    await message.answer(t(lang, "verify_queued"))
    await message.answer(t(lang, "ask_bio"), reply_markup=kb.skip_kb(lang))


@router.message(RegFSM.bio)
async def reg_bio(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    txt = (message.text or "").strip()
    if match_btn(txt, "btn_skip"):
        bio_val = ""
    else:
        if len(txt) > 400:
            return await message.answer(t(lang, "bio_too_long", count=len(txt)))
        bio_val = txt
    await db.update_user(user["user_id"], bio=bio_val, interests="", reg_step="geo")
    await state.set_state(RegFSM.geo)
    await message.answer(t(lang, "ask_geo"), reply_markup=kb.geo_kb(lang))


@router.message(RegFSM.geo)
async def reg_geo(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    if message.location:
        cc, country, city = await reverse_geocode(message.location.latitude, message.location.longitude)
        if not city and not cc:
            return await message.answer(t(lang, "geo_failed"), reply_markup=kb.geo_kb(lang))
        await db.update_user(
            user["user_id"],
            country_code=cc,
            country=country,
            city=city,
            has_geo=True,
        )
    elif match_btn(message.text or "", "btn_skip"):
        pass
    elif message.text and message.text.strip():
        city_name = message.text.strip()[:60]
        cc = detect_country_by_city(city_name)
        await db.update_user(
            user["user_id"],
            country_code=cc,
            city=city_name,
            has_geo=False,
        )
    else:
        return await message.answer(t(lang, "ask_geo"), reply_markup=kb.geo_kb(lang))

    updated = await db.get_user(user["user_id"])
    await finalize_registration(message, state, updated)


@router.message(RegFSM.username_check)
async def reg_username_check(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    await finalize_registration(message, state, user)


# --- Лента (FeedFSM) ---
@router.message(FeedFSM.browsing)
async def feed_action(message: Message, state: FSMContext) -> None:
    viewer = await db.get_user(message.from_user.id)
    if not viewer:
        return
    lang = viewer["lang"] or "ru"
    is_vip = db.is_vip_record(viewer)
    txt = message.text or ""
    data = await state.get_data()
    tid = data.get("current_target_id")

    if match_btn(txt, "btn_stop_feed"):
        await state.clear()
        return await message.answer(
            t(lang, "main_menu_title"),
            reply_markup=kb.main_menu_kb(lang, viewer["user_id"], viewer["role"]),
        )

    if match_btn(txt, "btn_rewind"):
        if not is_vip:
            return await message.answer(t(lang, "vip_only"), reply_markup=kb.feed_kb(lang, is_vip))
        last_skip = await db.pool.fetchrow(
            "SELECT id, target_id FROM likes_views WHERE viewer_id = $1 AND action = 'skip' ORDER BY viewed_at DESC LIMIT 1",
            viewer["user_id"],
        )
        if not last_skip:
            return await show_next_feed_card(message, state, viewer)
        await db.pool.execute("DELETE FROM likes_views WHERE id = $1", last_skip["id"])
        target = await db.get_user(last_skip["target_id"])
        if not target:
            return await show_next_feed_card(message, state, viewer)
        translated_bio = None
        if target["bio"] and target["lang"] != lang:
            translated_bio = await translate_text(target["bio"], target["lang"], lang)
        caption = format_profile_caption(lang, target, show_status=True, translated_bio=translated_bio)
        await state.update_data(current_target_id=target["user_id"])
        if target["photo_id"]:
            return await message.answer_photo(target["photo_id"], caption=caption, reply_markup=kb.feed_kb(lang, is_vip))
        return await message.answer(caption, reply_markup=kb.feed_kb(lang, is_vip))

    if not tid:
        return await show_next_feed_card(message, state, viewer)

    target = await db.get_user(tid)
    if not target:
        return await show_next_feed_card(message, state, viewer)

    if match_btn(txt, "btn_like"):
        await db.pool.execute(
            """
            INSERT INTO likes_views (viewer_id, target_id, action)
            VALUES ($1, $2, 'like')
            ON CONFLICT (viewer_id, target_id) DO UPDATE SET action = 'like', viewed_at = NOW()
            """,
            viewer["user_id"], tid,
        )
        await handle_mutual_or_notify(message, viewer, target, is_superlike=False)
        return await show_next_feed_card(message, state, viewer)

    if match_btn(txt, "btn_dislike"):
        await db.pool.execute(
            """
            INSERT INTO likes_views (viewer_id, target_id, action)
            VALUES ($1, $2, 'skip')
            ON CONFLICT (viewer_id, target_id) DO UPDATE SET action = 'skip', viewed_at = NOW()
            """,
            viewer["user_id"], tid,
        )
        return await show_next_feed_card(message, state, viewer)

    if match_btn(txt, "btn_superlike"):
        await state.set_state(FeedFSM.superlike_msg)
        return await message.answer(t(lang, "superlike_prompt"), reply_markup=kb.superlike_kb(lang))

    if match_btn(txt, "btn_report"):
        await state.set_state(FeedFSM.report_reason)
        return await message.answer(t(lang, "report_prompt"), reply_markup=kb.cancel_kb(lang))

    await show_next_feed_card(message, state, viewer)


@router.message(FeedFSM.superlike_msg)
async def feed_superlike_send(message: Message, state: FSMContext) -> None:
    viewer = await db.get_user(message.from_user.id)
    if not viewer:
        return
    lang = viewer["lang"] or "ru"
    is_vip = db.is_vip_record(viewer)
    data = await state.get_data()
    tid = data.get("current_target_id")
    if not tid:
        return await show_next_feed_card(message, state, viewer)

    msg_text = None
    voice_id = None
    vnote_id = None

    if message.voice and is_vip:
        voice_id = message.voice.file_id
    elif message.video_note and is_vip:
        vnote_id = message.video_note.file_id
    elif message.text:
        msg_text = message.text.strip()[:300]
    else:
        return await message.answer(t(lang, "vip_only"), reply_markup=kb.superlike_kb(lang))

    await db.pool.execute(
        """
        INSERT INTO likes_views (viewer_id, target_id, action, message_text, voice_file_id, video_note_file_id)
        VALUES ($1, $2, 'superlike', $3, $4, $5)
        ON CONFLICT (viewer_id, target_id)
        DO UPDATE SET action = 'superlike', message_text = $3, voice_file_id = $4, video_note_file_id = $5, viewed_at = NOW()
        """,
        viewer["user_id"], tid, msg_text, voice_id, vnote_id,
    )
    await message.answer(t(lang, "superlike_sent"))
    target = await db.get_user(tid)
    if target:
        await handle_mutual_or_notify(message, viewer, target, is_superlike=True)
    await show_next_feed_card(message, state, viewer)


@router.message(FeedFSM.report_reason)
async def feed_report_send(message: Message, state: FSMContext) -> None:
    viewer = await db.get_user(message.from_user.id)
    if not viewer:
        return
    lang = viewer["lang"] or "ru"
    data = await state.get_data()
    tid = data.get("current_target_id")
    reason = (message.text or "Жалоба").strip()[:300]

    if tid:
        await db.pool.execute(
            """
            INSERT INTO reports (reporter_id, reported_id, reason)
            VALUES ($1, $2, $3)
            ON CONFLICT (reporter_id, reported_id) DO UPDATE SET reason = $3, status = 'pending', created_at = NOW()
            """,
            viewer["user_id"], tid, reason,
        )
        await db.pool.execute(
            """
            INSERT INTO likes_views (viewer_id, target_id, action)
            VALUES ($1, $2, 'skip')
            ON CONFLICT (viewer_id, target_id) DO UPDATE SET action = 'skip', viewed_at = NOW()
            """,
            viewer["user_id"], tid,
        )
    await message.answer(t(lang, "report_sent"))
    await show_next_feed_card(message, state, viewer)


# --- Редактирование анкеты (EditProfileFSM) ---
@router.message(EditProfileFSM.photo)
async def edit_profile_photo(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    if not message.photo:
        return await message.answer(t(lang, "ask_photo"), reply_markup=kb.cancel_kb(lang))
    ph = message.photo[-1]
    if not await db.is_media_unique(ph.file_unique_id, user["user_id"]):
        return await message.answer(t(lang, "photo_duplicate"), reply_markup=kb.cancel_kb(lang))
    await db.update_user(user["user_id"], photo_id=ph.file_id, media_unique_id=ph.file_unique_id)
    await state.clear()
    await open_my_profile(message)


@router.message(EditProfileFSM.bio)
async def edit_profile_bio(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    txt = (message.text or "").strip()
    if match_btn(txt, "btn_skip"):
        bio_val = ""
    else:
        if len(txt) > 400:
            return await message.answer(t(lang, "bio_too_long", count=len(txt)), reply_markup=kb.cancel_kb(lang))
        bio_val = txt
    await db.update_user(user["user_id"], bio=bio_val, interests="")
    await state.clear()
    await open_my_profile(message)


@router.message(EditProfileFSM.geo)
async def edit_profile_geo(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    if message.location:
        cc, country, city = await reverse_geocode(message.location.latitude, message.location.longitude)
        if not city and not cc:
            return await message.answer(t(lang, "geo_failed"), reply_markup=kb.edit_geo_kb(lang))
        await db.update_user(user["user_id"], country_code=cc, country=country, city=city, has_geo=True)
    elif message.text and message.text.strip():
        city_name = message.text.strip()[:60]
        cc = detect_country_by_city(city_name)
        await db.update_user(user["user_id"], country_code=cc, city=city_name, has_geo=False)
    else:
        return await message.answer(t(lang, "ask_geo"), reply_markup=kb.edit_geo_kb(lang))

    await state.clear()
    await message.answer(t(lang, "geo_updated"))
    await open_my_profile(message)


@router.message(EditProfileFSM.vip_country)
async def edit_vip_country(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = user["lang"] or "ru"
    txt = (message.text or "").strip()
    chosen_code = None
    for code, labels in COUNTRY_LABELS.items():
        if txt in labels.values():
            chosen_code = code
            break
    if not chosen_code:
        return await message.answer(t(lang, "btn_vip_country"), reply_markup=kb.vip_country_kb(lang))
    val = None if chosen_code == "ALL" else chosen_code
    await db.update_user(user["user_id"], vip_filter_country=val)
    await state.clear()
    await open_my_profile(message)


@router.message(EditProfileFSM.change_lang)
async def switch_language(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    txt = (message.text or "").strip()
    chosen = next((code for code, label in LANG_NAMES.items() if label == txt), None)
    if not chosen:
        return await message.answer(t(user["lang"] or "ru", "choose_lang"), reply_markup=kb.lang_kb())
    await db.update_user(user["user_id"], lang=chosen)
    await state.clear()
    await message.answer(
        t(chosen, "main_menu_title"),
        reply_markup=kb.main_menu_kb(chosen, user["user_id"], user["role"]),
    )


# --- Общий обработчик кнопок главного меню и профиля ---
@router.message()
async def handle_menu_and_profile_buttons(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        user = await db.ensure_user(message.from_user.id, message.from_user.username)
    if user["reg_step"] != "completed":
        return await send_reg_step(message, state, user)

    lang = user["lang"] or "ru"
    txt = (message.text or "").strip()
    is_vip = db.is_vip_record(user)

    # 1. Смотреть анкеты
    if match_btn(txt, "btn_m1") or txt == "1":
        await state.clear()
        return await show_next_feed_card(message, state, user)

    # 3. Кто меня лайкнул
    if match_btn(txt, "btn_m3") or txt == "3":
        if not is_vip:
            return await message.answer(t(lang, "vip_only"))
        return await message.answer(
            t(lang, "likes_open_webapp"),
            reply_markup=kb.webapp_inline_kb(lang),
        )

    # 4. Моя анкета
    if match_btn(txt, "btn_m2") or txt == "4":
        await state.clear()
        return await open_my_profile(message)

    # 5. Помощь
    if match_btn(txt, "btn_m5") or txt == "5":
        return await message.answer(t(lang, "help_text"))

    # Язык / Til
    if match_btn(txt, "btn_lang"):
        await state.set_state(EditProfileFSM.change_lang)
        return await message.answer(t(lang, "choose_lang"), reply_markup=kb.lang_kb())

    # Кнопки внутри "Моя анкета"
    if match_btn(txt, "btn_edit_photo"):
        await state.set_state(EditProfileFSM.photo)
        return await message.answer(t(lang, "ask_photo"), reply_markup=kb.cancel_kb(lang))

    if match_btn(txt, "btn_edit_bio"):
        await state.set_state(EditProfileFSM.bio)
        return await message.answer(t(lang, "ask_bio"), reply_markup=kb.cancel_kb(lang))

    if match_btn(txt, "btn_edit_geo"):
        await state.set_state(EditProfileFSM.geo)
        return await message.answer(t(lang, "ask_geo"), reply_markup=kb.edit_geo_kb(lang))

    if match_btn(txt, "btn_toggle_pause"):
        new_active = not bool(user["is_active"])
        await db.update_user(user["user_id"], is_active=new_active)
        await message.answer(t(lang, "profile_resumed" if new_active else "profile_paused"))
        return await open_my_profile(message)

    if match_btn(txt, "btn_vip_country"):
        if not is_vip:
            return await message.answer(t(lang, "vip_only"))
        await state.set_state(EditProfileFSM.vip_country)
        return await message.answer(t(lang, "btn_vip_country"), reply_markup=kb.vip_country_kb(lang))

    await message.answer(
        t(lang, "main_menu_title"),
        reply_markup=kb.main_menu_kb(lang, user["user_id"], user["role"]),
    )
