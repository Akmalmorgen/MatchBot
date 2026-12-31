import html
import logging
from datetime import datetime, timezone
from typing import Optional, Tuple

from aiogram import Router, F
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import (
    Message,
    CallbackQuery,
    ReplyKeyboardRemove,
)

import config
import db
import matchmaking
import keyboards as kb
from locales import (
    t,
    match_btn,
    LANG_NAMES,
    COUNTRY_LABELS,
    country_label,
    translate_text,
)
from notifications import (
    safe_send_message,
    safe_send_voice,
    safe_send_video_note,
    safe_send_audio,
    notify_new_report,
    notify_refund_request,
    notify_verify_submitted,
)

logger = logging.getLogger(__name__)
router = Router()

DAILY_FREE_VIEWS = 30

COUNTRY_ALIASES = {
    "узбекистан": ("UZ", "Узбекистан"),
    "uzbekistan": ("UZ", "Узбекистан"),
    "o'zbekiston": ("UZ", "Узбекистан"),
    "o‘zbekiston": ("UZ", "Узбекистан"),
    "өзбекстан": ("UZ", "Узбекистан"),
    "özbegistan": ("UZ", "Узбекистан"),
    "özbəkistan": ("UZ", "Узбекистан"),
    "россия": ("RU", "Россия"),
    "рф": ("RU", "Россия"),
    "russia": ("RU", "Россия"),
    "rossiya": ("RU", "Россия"),
    "ресей": ("RU", "Россия"),
    "орусия": ("RU", "Россия"),
    "russiýa": ("RU", "Россия"),
    "rusiya": ("RU", "Россия"),
    "казахстан": ("KZ", "Казахстан"),
    "kazakhstan": ("KZ", "Казахстан"),
    "qozog'iston": ("KZ", "Казахстан"),
    "qozog‘iston": ("KZ", "Казахстан"),
    "қазақстан": ("KZ", "Казахстан"),
    "казакстан": ("KZ", "Казахстан"),
    "gazagystan": ("KZ", "Казахстан"),
    "qazaxıstan": ("KZ", "Казахстан"),
    "кыргызстан": ("KG", "Кыргызстан"),
    "киргизия": ("KG", "Кыргызстан"),
    "kyrgyzstan": ("KG", "Кыргызстан"),
    "qirg'iziston": ("KG", "Кыргызстан"),
    "qirg‘iziston": ("KG", "Кыргызстан"),
    "қырғызстан": ("KG", "Кыргызстан"),
    "gyrgyzystan": ("KG", "Кыргызстан"),
    "qırğızıstan": ("KG", "Кыргызстан"),
    "туркменистан": ("TM", "Туркменистан"),
    "туркмения": ("TM", "Туркменистан"),
    "turkmenistan": ("TM", "Туркменистан"),
    "turkmaniston": ("TM", "Туркменистан"),
    "түрікменстан": ("TM", "Туркменистан"),
    "түркмөнстан": ("TM", "Туркменистан"),
    "türkmenistan": ("TM", "Туркменистан"),
    "türkmənistan": ("TM", "Туркменистан"),
    "азербайджан": ("AZ", "Азербайджан"),
    "azerbaijan": ("AZ", "Азербайджан"),
    "ozarbayjon": ("AZ", "Азербайджан"),
    "әзербайжан": ("AZ", "Азербайджан"),
    "азербайжан": ("AZ", "Азербайджан"),
    "azerbaýjan": ("AZ", "Азербайджан"),
    "azərbaycan": ("AZ", "Азербайджан"),
}

CITY_TO_COUNTRY = {
    "ташкент": ("UZ", "Узбекистан"),
    "tashkent": ("UZ", "Узбекистан"),
    "toshkent": ("UZ", "Узбекистан"),
    "янгиюль": ("UZ", "Узбекистан"),
    "yangiyul": ("UZ", "Узбекистан"),
    "yangiyo'l": ("UZ", "Узбекистан"),
    "yangiyo‘l": ("UZ", "Узбекистан"),
    "самарканд": ("UZ", "Узбекистан"),
    "samarkand": ("UZ", "Узбекистан"),
    "бухара": ("UZ", "Узбекистан"),
    "bukhara": ("UZ", "Узбекистан"),
    "андижан": ("UZ", "Узбекистан"),
    "фергана": ("UZ", "Узбекистан"),
    "наманган": ("UZ", "Узбекистан"),
    "нукус": ("UZ", "Узбекистан"),
    "чирчик": ("UZ", "Узбекистан"),
    "ангрен": ("UZ", "Узбекистан"),
    "москва": ("RU", "Россия"),
    "moscow": ("RU", "Россия"),
    "санкт-петербург": ("RU", "Россия"),
    "питер": ("RU", "Россия"),
    "казань": ("RU", "Россия"),
    "екатеринбург": ("RU", "Россия"),
    "новосибирск": ("RU", "Россия"),
    "краснодар": ("RU", "Россия"),
    "алматы": ("KZ", "Казахстан"),
    "almaty": ("KZ", "Казахстан"),
    "астана": ("KZ", "Казахстан"),
    "astana": ("KZ", "Казахстан"),
    "шымкент": ("KZ", "Казахстан"),
    "бишкек": ("KG", "Кыргызстан"),
    "bishkek": ("KG", "Кыргызстан"),
    "ош": ("KG", "Кыргызстан"),
    "ашхабад": ("TM", "Туркменистан"),
    "ashgabat": ("TM", "Туркменистан"),
    "баку": ("AZ", "Азербайджан"),
    "baku": ("AZ", "Азербайджан"),
    "гянджа": ("AZ", "Азербайджан"),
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
    geo_label = State()
    username_check = State()


class FeedFSM(StatesGroup):
    browsing = State()
    superlike_msg = State()
    report_reason = State()


class EditProfileFSM(StatesGroup):
    menu = State()
    name = State()
    gender = State()
    target_gender = State()
    verify_video = State()
    photo = State()
    bio = State()
    geo = State()
    geo_label = State()
    vip_country = State()
    change_lang = State()


class VipMenuFSM(StatesGroup):
    menu = State()


def parse_country_city(raw_text: str) -> Optional[Tuple[Optional[str], str, str]]:
    clean = " ".join(raw_text.strip().split())
    if not clean:
        return None

    if "," in clean:
        left, right = [p.strip() for p in clean.split(",", 1)]
        if not left or not right:
            return None
        low_left = left.lower()
        low_right = right.lower()

        if low_left in COUNTRY_ALIASES:
            cc, c_name = COUNTRY_ALIASES[low_left]
            return cc, c_name, right[:60]

        if low_right in COUNTRY_ALIASES:
            cc, c_name = COUNTRY_ALIASES[low_right]
            return cc, c_name, left[:60]

        return None, left[:40], right[:60]

    low = clean.lower()
    if low in CITY_TO_COUNTRY:
        cc, c_name = CITY_TO_COUNTRY[low]
        return cc, c_name, clean[:60]

    return None


def format_location_display(cc: Optional[str], country: Optional[str], city: Optional[str], lang: str) -> str:
    parts = []
    if cc:
        parts.append(country_label(cc, lang))
    elif country:
        parts.append(html.escape(country))
    if city:
        parts.append(html.escape(city))
    return ", ".join(parts)


def format_online_status(user, lang: str) -> str:
    last_active = db.rec_get(user, "last_active_at")
    if not last_active:
        return t(lang, "online_recent")
    if last_active.tzinfo is None:
        last_active = last_active.replace(tzinfo=timezone.utc)
    diff = (datetime.now(timezone.utc) - last_active.astimezone(timezone.utc)).total_seconds()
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
    if db.rec_get(target, "is_verified"):
        badges.append("☑️")
    if db.is_vip_record(target):
        badges.append("👑" if db.rec_get(target, "gender") == "F" else "💎")
    badge_str = (" " + "".join(badges)) if badges else ""

    name = html.escape(db.rec_get(target, "name") or t(viewer_lang, "unnamed_user"))
    age = db.rec_get(target, "age") or ""
    lines = [f"<b>{name}, {age}</b>{badge_str}"]

    loc_str = format_location_display(
        db.rec_get(target, "country_code"),
        db.rec_get(target, "country"),
        db.rec_get(target, "city"),
        viewer_lang,
    )
    if not loc_str and db.rec_get(target, "geo_lat") is not None and db.rec_get(target, "geo_lon") is not None:
        loc_str = t(viewer_lang, "geo_location")
    if loc_str:
        lines.append(f"📍 {loc_str}")

    bio_text = translated_bio if translated_bio is not None else (db.rec_get(target, "bio") or "")
    if bio_text.strip():
        lines.append(f"\n{html.escape(bio_text.strip())}")

    if show_status:
        lines.append(f"\n{format_online_status(target, viewer_lang)}")

    return "\n".join(lines)


def format_vip_status_label(user, lang: str) -> str:
    if db.rec_get(user, "is_lifetime_vip"):
        return t(lang, "vip_status_lifetime")
    vip_until = db.rec_get(user, "vip_until")
    if vip_until:
        if vip_until.tzinfo is None:
            vip_until = vip_until.replace(tzinfo=timezone.utc)
        if vip_until.astimezone(timezone.utc) > datetime.now(timezone.utc):
            date_str = vip_until.astimezone(timezone.utc).strftime("%d.%m.%Y")
            return t(lang, "vip_status_active", date=date_str)
    return t(lang, "vip_status_inactive")


async def send_reg_step(message: Message, state: FSMContext, user, is_start: bool = False) -> None:
    lang = db.rec_get(user, "lang") or "ru"
    step = db.rec_get(user, "reg_step")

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
    else:
        logger.warning(
            "Unknown registration step %r for user %s; restarting onboarding",
            step,
            user["user_id"],
        )
        await db.update_user(user["user_id"], reg_step="lang")
        await state.set_state(RegFSM.lang)
        await message.answer(t(lang, "choose_lang"), reply_markup=kb.lang_kb())


async def finalize_registration(message: Message, state: FSMContext, user) -> None:
    lang = db.rec_get(user, "lang") or "ru"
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
        await safe_send_message(
            message.bot,
            reward["inviter_id"],
            t(reward["lang"], "ref_reward", count=reward["count"], days=reward["days"]),
            context=f"ref_reward:{user['user_id']}",
        )

    await state.clear()
    updated = await db.get_user(user["user_id"])
    await message.answer(t(lang, "reg_done"))
    await message.answer(
        t(lang, "main_menu_title"),
        reply_markup=kb.main_menu_kb(lang, updated["user_id"], updated["role"]),
    )

    # Кружок остаётся в draft и НЕ попадает в очередь админа автоматически до явного подтверждения
    draft = await db.get_latest_verify_draft(updated["user_id"])
    if draft:
        await message.answer(
            t(lang, "verify_draft_prompt_after_reg"),
            reply_markup=kb.verify_draft_inline(lang, draft["id"]),
        )


async def open_my_profile(message: Message, state: Optional[FSMContext] = None) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    lang = db.rec_get(user, "lang") or "ru"
    is_vip = db.is_vip_record(user)
    caption = format_profile_caption(lang, user, show_status=True)
    if not db.rec_get(user, "is_active"):
        caption += f"\n\n{t(lang, 'profile_paused')}"

    if state:
        await state.set_state(EditProfileFSM.menu)

    if db.rec_get(user, "photo_id"):
        await message.answer_photo(
            user["photo_id"],
            caption=caption,
            reply_markup=kb.profile_kb(lang, is_vip),
        )
    else:
        await message.answer(caption, reply_markup=kb.profile_kb(lang, is_vip))


async def open_vip_menu(message: Message, state: FSMContext, user) -> None:
    lang = db.rec_get(user, "lang") or "ru"
    status_str = format_vip_status_label(user, lang)
    await state.set_state(VipMenuFSM.menu)
    await message.answer(
        t(lang, "vip_menu_title", status=status_str),
        reply_markup=kb.vip_menu_kb(lang),
    )


async def fetch_next_candidate(viewer):
    return await matchmaking.find_next_candidate(viewer)


async def _render_feed_card(message: Message, state: FSMContext, viewer, candidate) -> None:
    lang = db.rec_get(viewer, "lang") or "ru"
    is_vip = db.is_vip_record(viewer)
    translated_bio = None
    c_bio = db.rec_get(candidate, "bio") or ""
    c_lang = db.rec_get(candidate, "lang") or "ru"
    if c_bio and c_lang != lang:
        translated_bio = await translate_text(c_bio, c_lang, lang)
    caption = format_profile_caption(lang, candidate, show_status=True, translated_bio=translated_bio)
    await state.set_state(FeedFSM.browsing)
    await state.update_data(current_target_id=candidate["user_id"])
    if db.rec_get(candidate, "photo_id"):
        await message.answer_photo(
            candidate["photo_id"],
            caption=caption,
            reply_markup=kb.feed_kb(lang, is_vip),
        )
    else:
        await message.answer(caption, reply_markup=kb.feed_kb(lang, is_vip))


async def show_current_or_next_feed_card(message: Message, state: FSMContext, user=None) -> None:
    """Возвращает пользователя к текущей анкете (например, при отмене супер-лайка или жалобы)."""
    viewer = user or await db.get_user(message.from_user.id)
    if not viewer:
        return
    data = await state.get_data()
    tid = data.get("current_target_id")
    if tid:
        candidate = await db.get_user(tid)
        if candidate and db.rec_get(candidate, "is_active") and not db.is_user_banned(candidate):
            return await _render_feed_card(message, state, viewer, candidate)
    await show_next_feed_card(message, state, viewer)


async def show_next_feed_card(message: Message, state: FSMContext, user=None) -> None:
    viewer = user or await db.get_user(message.from_user.id)
    if not viewer:
        return
    lang = db.rec_get(viewer, "lang") or "ru"
    is_vip = db.is_vip_record(viewer)

    if not is_vip:
        today = datetime.now(timezone.utc).date()
        views = db.rec_get(viewer, "daily_views") or 0
        views_date = db.rec_get(viewer, "daily_views_date")
        if views_date != today:
            views = 0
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
        views = db.rec_get(viewer, "daily_views") or 0
        new_views = (views + 1) if db.rec_get(viewer, "daily_views_date") == today else 1
        await db.update_user(viewer["user_id"], daily_views=new_views, daily_views_date=today)

    await _render_feed_card(message, state, viewer, candidate)


async def _forward_superlike_media(
    bot,
    target_id: int,
    *,
    voice_file_id: Optional[str] = None,
    video_note_file_id: Optional[str] = None,
    audio_file_id: Optional[str] = None,
) -> None:
    if voice_file_id:
        await safe_send_voice(bot, target_id, voice_file_id, context=f"superlike_voice:{target_id}")
    elif video_note_file_id:
        await safe_send_video_note(bot, target_id, video_note_file_id, context=f"superlike_vnote:{target_id}")
    elif audio_file_id:
        await safe_send_audio(bot, target_id, audio_file_id, context=f"superlike_audio:{target_id}")


async def handle_mutual_or_notify(
    message: Message,
    viewer,
    target,
    is_superlike: bool = False,
    *,
    message_text: Optional[str] = None,
    voice_file_id: Optional[str] = None,
    video_note_file_id: Optional[str] = None,
    audio_file_id: Optional[str] = None,
) -> None:
    vid = viewer["user_id"]
    tid = target["user_id"]
    reverse = await db.pool.fetchrow(
        "SELECT action FROM likes_views WHERE viewer_id = $1 AND target_id = $2",
        tid, vid,
    )
    v_lang = db.rec_get(viewer, "lang") or "ru"
    t_lang = db.rec_get(target, "lang") or "ru"
    has_media = bool(voice_file_id or video_note_file_id or audio_file_id)

    translated_note = None
    if is_superlike and message_text:
        raw_msg = message_text.strip()
        if raw_msg:
            if v_lang != t_lang:
                raw_msg = await translate_text(raw_msg, v_lang, t_lang)
            translated_note = html.escape(raw_msg)

    if reverse and reverse["action"] in ("like", "superlike", "matched"):
        await db.pool.execute(
            "UPDATE likes_views SET action = 'matched' WHERE (viewer_id = $1 AND target_id = $2) OR (viewer_id = $2 AND target_id = $1)",
            vid, tid,
        )
        t_name = html.escape(db.rec_get(target, "name") or t(v_lang, "unnamed_user"))
        v_name = html.escape(db.rec_get(viewer, "name") or t(t_lang, "unnamed_user"))
        await message.answer(
            t(v_lang, "match_msg", name=t_name, age=db.rec_get(target, "age") or "?"),
            reply_markup=kb.dm_url_inline(lang=v_lang, username=db.rec_get(target, "username"), user_id=tid),
        )
        match_text = t(t_lang, "match_msg", name=v_name, age=db.rec_get(viewer, "age") or "?")
        if translated_note:
            match_text += "\n\n" + t(t_lang, "match_note_with_msg", text=translated_note)
        await safe_send_message(
            message.bot,
            tid,
            match_text,
            reply_markup=kb.dm_url_inline(lang=t_lang, username=db.rec_get(viewer, "username"), user_id=vid),
            context=f"match_notify:{vid}->{tid}",
        )
        if is_superlike and has_media:
            await _forward_superlike_media(
                message.bot,
                tid,
                voice_file_id=voice_file_id,
                video_note_file_id=video_note_file_id,
                audio_file_id=audio_file_id,
            )
    else:
        if is_superlike:
            if translated_note:
                notify_text = t(t_lang, "new_superlike_text_notify", text=translated_note)
            elif has_media:
                notify_text = t(t_lang, "new_superlike_media_notify")
            else:
                notify_text = t(t_lang, "new_superlike_notify")
            await safe_send_message(
                message.bot,
                tid,
                notify_text,
                context=f"superlike_notify:{vid}->{tid}",
            )
            if has_media:
                await _forward_superlike_media(
                    message.bot,
                    tid,
                    voice_file_id=voice_file_id,
                    video_note_file_id=video_note_file_id,
                    audio_file_id=audio_file_id,
                )
        else:
            await safe_send_message(
                message.bot,
                tid,
                t(t_lang, "new_like_notify"),
                context=f"like_notify:{vid}->{tid}",
            )


# --- Вход в бота (поддержка deep-link ссылок приглашений) ---
@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    parts = (message.text or "").split(maxsplit=1)
    ref_arg = parts[1].strip() if len(parts) > 1 else None
    user = await db.ensure_user(message.from_user.id, message.from_user.username, ref_code_arg=ref_arg)

    if db.rec_get(user, "reg_step") != "completed":
        return await send_reg_step(message, state, user, is_start=True)

    lang = db.rec_get(user, "lang") or "ru"
    display_name = html.escape(db.rec_get(user, "name") or message.from_user.first_name or t(lang, "unnamed_user"))
    await message.answer(
        t(lang, "welcome_back", name=display_name),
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
    lang = db.rec_get(user, "lang") or "ru"
    if not match_btn(message.text or "", "btn_accept_rules"):
        return await message.answer(t(lang, "rules_text"), reply_markup=kb.rules_kb(lang))
    await db.update_user(user["user_id"], rules_accepted=True, reg_step="name")
    await state.set_state(RegFSM.name)
    await message.answer(t(lang, "ask_name"), reply_markup=ReplyKeyboardRemove())


@router.message(RegFSM.name)
async def reg_name(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = db.rec_get(user, "lang") or "ru"
    name = (message.text or "").strip()
    if len(name) < 2 or len(name) > 30:
        return await message.answer(t(lang, "ask_name"))
    await db.update_user(user["user_id"], name=name, reg_step="age")
    await state.set_state(RegFSM.age)
    await message.answer(t(lang, "ask_age"))


@router.message(RegFSM.age)
async def reg_age(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = db.rec_get(user, "lang") or "ru"
    raw = (message.text or "").strip()
    if not raw.isdigit() or not (12 <= int(raw) <= 35):
        return await message.answer(t(lang, "bad_age"))
    await db.update_user(user["user_id"], age=int(raw), reg_step="gender")
    await state.set_state(RegFSM.gender)
    await message.answer(t(lang, "ask_gender"), reply_markup=kb.gender_kb(lang))


@router.message(RegFSM.gender)
async def reg_gender(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = db.rec_get(user, "lang") or "ru"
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
    lang = db.rec_get(user, "lang") or "ru"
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
    lang = db.rec_get(user, "lang") or "ru"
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
    lang = db.rec_get(user, "lang") or "ru"
    if not message.video_note or message.forward_origin is not None:
        return await message.answer(t(lang, "bad_verify_video"))
    # Сохраняем кружок как черновик (draft), НЕ отправляя автоматически в очередь админа
    await db.save_verify_draft(user["user_id"], message.video_note.file_id)
    await db.update_user(user["user_id"], reg_step="bio")
    await state.set_state(RegFSM.bio)
    await message.answer(t(lang, "verify_queued"))
    await message.answer(t(lang, "ask_bio"), reply_markup=kb.skip_kb(lang))


@router.message(RegFSM.bio)
async def reg_bio(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = db.rec_get(user, "lang") or "ru"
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
    lang = db.rec_get(user, "lang") or "ru"
    txt = (message.text or "").strip()

    if message.location:
        location = message.location
        if not (-90 <= location.latitude <= 90 and -180 <= location.longitude <= 180):
            return await message.answer(t(lang, "ask_geo"), reply_markup=kb.geo_kb(lang))
        await db.update_user(
            user["user_id"],
            country_code=None,
            country=None,
            city=None,
            geo_lat=location.latitude,
            geo_lon=location.longitude,
            has_geo=True,
        )
        await state.set_state(RegFSM.geo_label)
        return await message.answer(
            t(lang, "geo_name_prompt"),
            reply_markup=kb.geo_label_kb(lang),
        )
    elif txt and not match_btn(txt, "btn_skip"):
        parsed = parse_country_city(txt)
        if not parsed:
            return await message.answer(t(lang, "geo_bad_format"), reply_markup=kb.geo_kb(lang))
        cc, country, city = parsed
        await db.update_user(
            user["user_id"],
            country_code=cc,
            country=country,
            city=city,
            geo_lat=None,
            geo_lon=None,
            has_geo=True,
        )
        loc_str = format_location_display(cc, country, city, lang)
        await message.answer(t(lang, "geo_updated", loc=loc_str))
    elif not match_btn(txt, "btn_skip"):
        return await message.answer(t(lang, "ask_geo"), reply_markup=kb.geo_kb(lang))

    updated = await db.get_user(user["user_id"])
    await finalize_registration(message, state, updated)


@router.message(RegFSM.geo_label)
async def reg_geo_label(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    lang = db.rec_get(user, "lang") or "ru"
    txt = (message.text or "").strip()
    if not match_btn(txt, "btn_skip"):
        parsed = parse_country_city(txt)
        if not parsed:
            return await message.answer(
                t(lang, "geo_bad_format"),
                reply_markup=kb.geo_label_kb(lang),
            )
        cc, country, city = parsed
        await db.update_user(
            user["user_id"],
            country_code=cc,
            country=country,
            city=city,
            has_geo=True,
        )

    updated = await db.get_user(user["user_id"])
    await finalize_registration(message, state, updated)


@router.message(RegFSM.username_check)
async def reg_username_check(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    await finalize_registration(message, state, user)


# --- Подтверждение отправки черновика кружка на модерацию ---
@router.callback_query(F.data.startswith("verify_submit:"))
async def cb_verify_submit(call: CallbackQuery) -> None:
    user = await db.get_user(call.from_user.id)
    if not user:
        return await call.answer("Пользователь не найден.", show_alert=True)
    lang = db.rec_get(user, "lang") or "ru"
    try:
        req_id = int(call.data.split(":", 1)[1])
    except (IndexError, ValueError):
        return await call.answer(t(lang, "verify_already_submitted"), show_alert=True)

    submitted = await db.submit_verify_request(user["user_id"], req_id)
    if not submitted:
        return await call.answer(t(lang, "verify_already_submitted"), show_alert=True)

    await call.answer()
    try:
        await call.message.edit_text(t(lang, "verify_submitted"))
    except Exception as e:
        logger.warning("Failed to edit verify_submit message for user %s: %s", user["user_id"], e)
        await call.message.answer(t(lang, "verify_submitted"))

    await notify_verify_submitted(
        call.bot,
        submitted["id"],
        user["user_id"],
        db.rec_get(user, "name"),
        db.rec_get(user, "age"),
        db.rec_get(user, "gender"),
        db.rec_get(user, "username"),
    )


@router.callback_query(F.data.startswith("verify_retake:"))
async def cb_verify_retake(call: CallbackQuery, state: FSMContext) -> None:
    user = await db.get_user(call.from_user.id)
    if not user:
        return await call.answer("Пользователь не найден.", show_alert=True)
    lang = db.rec_get(user, "lang") or "ru"
    await call.answer()
    await state.set_state(EditProfileFSM.verify_video)
    await call.message.answer(t(lang, "ask_verify_video"), reply_markup=kb.cancel_kb(lang))


# --- Лента (FeedFSM) ---
@router.message(FeedFSM.browsing)
async def feed_action(message: Message, state: FSMContext) -> None:
    viewer = await db.get_user(message.from_user.id)
    if not viewer:
        return
    lang = db.rec_get(viewer, "lang") or "ru"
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
        return await _render_feed_card(message, state, viewer, target)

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
        await db.mark_like_seen(tid, viewer["user_id"])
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
        await db.mark_like_seen(tid, viewer["user_id"])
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
    lang = db.rec_get(viewer, "lang") or "ru"
    is_vip = db.is_vip_record(viewer)
    txt = (message.text or "").strip()

    if match_btn(txt, "btn_cancel"):
        return await show_current_or_next_feed_card(message, state, viewer)

    data = await state.get_data()
    tid = data.get("current_target_id")
    if not tid:
        return await show_next_feed_card(message, state, viewer)

    msg_text = None
    voice_id = None
    vnote_id = None
    audio_id = None

    if message.voice or message.video_note or message.audio:
        if not is_vip:
            return await message.answer(t(lang, "vip_only"), reply_markup=kb.superlike_kb(lang))
        if message.voice:
            voice_id = message.voice.file_id
        elif message.video_note:
            vnote_id = message.video_note.file_id
        else:
            audio_id = message.audio.file_id
    elif message.text:
        msg_text = txt[:300]
    else:
        return await message.answer(t(lang, "bad_superlike_media"), reply_markup=kb.superlike_kb(lang))

    await db.pool.execute(
        """
        INSERT INTO likes_views (
            viewer_id, target_id, action, message_text, voice_file_id, video_note_file_id, audio_file_id
        )
        VALUES ($1, $2, 'superlike', $3, $4, $5, $6)
        ON CONFLICT (viewer_id, target_id)
        DO UPDATE SET action = 'superlike', message_text = $3, voice_file_id = $4,
                      video_note_file_id = $5, audio_file_id = $6, viewed_at = NOW(),
                      is_seen_by_target = FALSE
        """,
        viewer["user_id"], tid, msg_text, voice_id, vnote_id, audio_id,
    )
    await db.mark_like_seen(tid, viewer["user_id"])
    await message.answer(t(lang, "superlike_sent"))
    target = await db.get_user(tid)
    if target:
        await handle_mutual_or_notify(
            message,
            viewer,
            target,
            is_superlike=True,
            message_text=msg_text,
            voice_file_id=voice_id,
            video_note_file_id=vnote_id,
            audio_file_id=audio_id,
        )
    await show_next_feed_card(message, state, viewer)


@router.message(FeedFSM.report_reason)
async def feed_report_send(message: Message, state: FSMContext) -> None:
    viewer = await db.get_user(message.from_user.id)
    if not viewer:
        return
    lang = db.rec_get(viewer, "lang") or "ru"
    txt = (message.text or "").strip()

    if match_btn(txt, "btn_cancel"):
        return await show_current_or_next_feed_card(message, state, viewer)

    data = await state.get_data()
    tid = data.get("current_target_id")
    reason = (txt or "Жалоба")[:300]

    if tid:
        rep = await db.add_report(viewer["user_id"], tid, reason)
        await db.pool.execute(
            """
            INSERT INTO likes_views (viewer_id, target_id, action)
            VALUES ($1, $2, 'skip')
            ON CONFLICT (viewer_id, target_id) DO UPDATE SET action = 'skip', viewed_at = NOW()
            """,
            viewer["user_id"], tid,
        )
        await db.mark_like_seen(tid, viewer["user_id"])
        if rep and rep["should_notify"]:
            await notify_new_report(message.bot, rep["id"], viewer["user_id"], tid, reason)
    await message.answer(t(lang, "report_sent"))
    await show_next_feed_card(message, state, viewer)


# --- VIP-меню и оплата Stars (VipMenuFSM) ---
@router.message(VipMenuFSM.menu)
async def vip_menu_actions(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    lang = db.rec_get(user, "lang") or "ru"
    txt = (message.text or "").strip()

    if match_btn(txt, "btn_stop_feed") or match_btn(txt, "btn_back"):
        await state.clear()
        return await message.answer(
            t(lang, "main_menu_title"),
            reply_markup=kb.main_menu_kb(lang, user["user_id"], user["role"]),
        )

    if match_btn(txt, "btn_vip_ref"):
        me = await message.bot.get_me()
        ref_code = await db.ensure_ref_code(user["user_id"])
        link = f"https://t.me/{me.username}?start={ref_code}"
        count = db.rec_get(user, "referrals_count") or 0
        return await message.answer(
            t(lang, "ref_info", link=link, count=count),
            reply_markup=kb.vip_menu_kb(lang),
        )

    if match_btn(txt, "btn_vip_refunds"):
        from handlers.vip_payments import show_user_refunds
        return await show_user_refunds(message, user)

    await open_vip_menu(message, state, user)


@router.callback_query(F.data.startswith("refund:"))
async def cb_request_refund(call: CallbackQuery) -> None:
    user = await db.get_user(call.from_user.id)
    if not user:
        return await call.answer(t("ru", "user_not_found_msg"), show_alert=True)
    lang = db.rec_get(user, "lang") or "ru"
    try:
        pid = int(call.data.split(":", 1)[1])
    except (IndexError, ValueError):
        return await call.answer(t(lang, "refund_invalid_msg"), show_alert=True)

    payment = await db.request_payment_refund(user["user_id"], pid)
    if not payment:
        return await call.answer(t(lang, "refund_not_eligible"), show_alert=True)

    await call.answer()
    try:
        await call.message.edit_text(
            f"{t(lang, 'refund_requested')}\n#{payment['id']} ({payment['tariff']} — {payment['amount']} ⭐)",
            reply_markup=kb.contact_admin_inline(lang),
        )
    except Exception as e:
        logger.warning("Failed to edit refund request message #%s: %s", payment["id"], e)
        await call.message.answer(
            t(lang, "refund_requested"),
            reply_markup=kb.contact_admin_inline(lang),
        )

    await notify_refund_request(
        call.bot,
        payment["id"],
        user["user_id"],
        payment["amount"],
        payment["tariff"],
        reply_markup=kb.admin_refund_inline(payment["id"]),
    )


@router.callback_query(F.data == "open_likes_fallback")
async def cb_open_likes_fallback(call: CallbackQuery) -> None:
    await call.answer()
    user = await db.get_user(call.from_user.id)
    if not user:
        return
    lang = db.rec_get(user, "lang") or "ru"
    if not db.is_user_vip(user):
        return await call.message.answer(t(lang, "vip_only"))
    rows = await db.get_incoming_likes(user["user_id"])
    if not rows:
        return await call.message.answer(t(lang, "feed_empty"))
    for r in rows:
        name_safe = html.escape(db.rec_get(r, "name") or t(lang, "unnamed_user"))
        line = f"❤️ <b>{name_safe}, {db.rec_get(r, 'age') or '?'}</b>"
        msg_txt = db.rec_get(r, "message_text")
        if msg_txt:
            t_lang = db.rec_get(r, "lang") or "ru"
            translated = await translate_text(msg_txt, t_lang, lang) if t_lang != lang else msg_txt
            line += f"\n💌 <i>{html.escape(translated)}</i>"
        await safe_send_message(
            call.bot,
            user["user_id"],
            line,
            reply_markup=kb.dm_url_inline(lang=lang, username=db.rec_get(r, "username"), user_id=r["user_id"]),
            context="open_likes_fallback",
        )


# --- Редактирование анкеты (EditProfileFSM) ---
@router.message(EditProfileFSM.menu)
async def edit_profile_menu_actions(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    lang = db.rec_get(user, "lang") or "ru"
    txt = (message.text or "").strip()
    is_vip = db.is_vip_record(user)

    if match_btn(txt, "btn_stop_feed") or match_btn(txt, "btn_back"):
        await state.clear()
        return await message.answer(
            t(lang, "main_menu_title"),
            reply_markup=kb.main_menu_kb(lang, user["user_id"], user["role"]),
        )

    if match_btn(txt, "btn_edit_photo"):
        await state.set_state(EditProfileFSM.photo)
        return await message.answer(t(lang, "ask_photo"), reply_markup=kb.cancel_kb(lang))

    if match_btn(txt, "btn_edit_name"):
        await state.set_state(EditProfileFSM.name)
        return await message.answer(t(lang, "ask_name"), reply_markup=kb.cancel_kb(lang))

    if match_btn(txt, "btn_edit_bio"):
        await state.set_state(EditProfileFSM.bio)
        return await message.answer(t(lang, "ask_bio"), reply_markup=kb.cancel_kb(lang))

    if match_btn(txt, "btn_edit_geo"):
        await state.set_state(EditProfileFSM.geo)
        return await message.answer(t(lang, "ask_geo"), reply_markup=kb.edit_geo_kb(lang))

    if match_btn(txt, "btn_edit_gender"):
        await state.set_state(EditProfileFSM.gender)
        return await message.answer(t(lang, "ask_gender"), reply_markup=kb.gender_kb(lang))

    if match_btn(txt, "btn_edit_target_gender"):
        await state.set_state(EditProfileFSM.target_gender)
        return await message.answer(t(lang, "ask_target_gender"), reply_markup=kb.target_gender_kb(lang))

    if match_btn(txt, "btn_reverify"):
        await state.set_state(EditProfileFSM.verify_video)
        return await message.answer(t(lang, "ask_verify_video"), reply_markup=kb.cancel_kb(lang))

    if match_btn(txt, "btn_toggle_pause"):
        new_active = not bool(db.rec_get(user, "is_active"))
        await db.update_user(user["user_id"], is_active=new_active)
        await message.answer(t(lang, "profile_resumed" if new_active else "profile_paused"))
        return await open_my_profile(message, state)

    if match_btn(txt, "btn_vip_country"):
        if not is_vip:
            return await message.answer(t(lang, "vip_only"), reply_markup=kb.profile_kb(lang, is_vip))
        await state.set_state(EditProfileFSM.vip_country)
        return await message.answer(t(lang, "btn_vip_country"), reply_markup=kb.vip_country_kb(lang))

    await open_my_profile(message, state)


@router.message(EditProfileFSM.gender)
async def edit_profile_gender(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    lang = db.rec_get(user, "lang") or "ru"
    txt = message.text or ""
    if match_btn(txt, "btn_male"):
        gender = "M"
    elif match_btn(txt, "btn_female"):
        gender = "F"
    else:
        return await message.answer(t(lang, "ask_gender"), reply_markup=kb.gender_kb(lang))

    # Закрываем старые черновики/pending, чтобы прошлый кружок не всплывал в очереди после смены пола
    await db.cancel_user_verifications(user["user_id"], reset_verified=True)
    await db.update_user(
        user["user_id"],
        gender=gender,
        is_verified=False,
        verify_pending=False,
        verify_status="none",
        verify_video_id=None,
    )
    await state.set_state(EditProfileFSM.verify_video)
    await message.answer(t(lang, "ask_verify_video"), reply_markup=kb.cancel_kb(lang))


@router.message(EditProfileFSM.verify_video)
async def edit_profile_verify_video(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    lang = db.rec_get(user, "lang") or "ru"
    if match_btn(message.text or "", "btn_cancel"):
        return await open_my_profile(message, state)
    if not message.video_note or message.forward_origin is not None:
        return await message.answer(t(lang, "bad_verify_video"), reply_markup=kb.cancel_kb(lang))

    draft = await db.save_verify_draft(user["user_id"], message.video_note.file_id)
    await message.answer(
        t(lang, "verify_draft_saved"),
        reply_markup=kb.verify_draft_inline(lang, draft["id"]),
    )
    await open_my_profile(message, state)


@router.message(EditProfileFSM.target_gender)
async def edit_profile_target_gender(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    lang = db.rec_get(user, "lang") or "ru"
    txt = message.text or ""
    if match_btn(txt, "btn_target_male"):
        target_gender = "M"
    elif match_btn(txt, "btn_target_female"):
        target_gender = "F"
    elif match_btn(txt, "btn_target_all"):
        target_gender = "ALL"
    else:
        return await message.answer(t(lang, "ask_target_gender"), reply_markup=kb.target_gender_kb(lang))

    await db.update_user(user["user_id"], target_gender=target_gender)
    await open_my_profile(message, state)


@router.message(EditProfileFSM.name)
async def edit_profile_name(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    lang = db.rec_get(user, "lang") or "ru"
    name = (message.text or "").strip()
    if match_btn(name, "btn_cancel"):
        return await open_my_profile(message, state)
    if not 2 <= len(name) <= 30:
        return await message.answer(t(lang, "ask_name"), reply_markup=kb.cancel_kb(lang))
    await db.update_user(user["user_id"], name=name)
    await open_my_profile(message, state)


@router.message(EditProfileFSM.photo)
async def edit_profile_photo(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = db.rec_get(user, "lang") or "ru"
    if match_btn(message.text or "", "btn_cancel"):
        return await open_my_profile(message, state)
    if not message.photo:
        return await message.answer(t(lang, "ask_photo"), reply_markup=kb.cancel_kb(lang))
    ph = message.photo[-1]
    if not await db.is_media_unique(ph.file_unique_id, user["user_id"]):
        return await message.answer(t(lang, "photo_duplicate"), reply_markup=kb.cancel_kb(lang))
    await db.update_user(user["user_id"], photo_id=ph.file_id, media_unique_id=ph.file_unique_id)
    await open_my_profile(message, state)


@router.message(EditProfileFSM.bio)
async def edit_profile_bio(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = db.rec_get(user, "lang") or "ru"
    txt = (message.text or "").strip()
    if match_btn(txt, "btn_cancel"):
        return await open_my_profile(message, state)
    if match_btn(txt, "btn_skip"):
        bio_val = ""
    else:
        if len(txt) > 400:
            return await message.answer(t(lang, "bio_too_long", count=len(txt)), reply_markup=kb.cancel_kb(lang))
        bio_val = txt
    await db.update_user(user["user_id"], bio=bio_val, interests="")
    await open_my_profile(message, state)


@router.message(EditProfileFSM.geo)
async def edit_profile_geo(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = db.rec_get(user, "lang") or "ru"
    txt = (message.text or "").strip()
    if match_btn(txt, "btn_cancel"):
        return await open_my_profile(message, state)
    if message.location:
        location = message.location
        if not (-90 <= location.latitude <= 90 and -180 <= location.longitude <= 180):
            return await message.answer(t(lang, "ask_geo"), reply_markup=kb.edit_geo_kb(lang))
        await db.update_user(
            user["user_id"],
            country_code=None,
            country=None,
            city=None,
            geo_lat=location.latitude,
            geo_lon=location.longitude,
            has_geo=True,
        )
        await state.set_state(EditProfileFSM.geo_label)
        return await message.answer(
            t(lang, "geo_name_prompt"),
            reply_markup=kb.geo_label_kb(lang, edit=True),
        )
    if not txt:
        return await message.answer(t(lang, "ask_geo"), reply_markup=kb.edit_geo_kb(lang))

    parsed = parse_country_city(txt)
    if not parsed:
        return await message.answer(t(lang, "geo_bad_format"), reply_markup=kb.edit_geo_kb(lang))

    cc, country, city = parsed
    await db.update_user(
        user["user_id"],
        country_code=cc,
        country=country,
        city=city,
        geo_lat=None,
        geo_lon=None,
        has_geo=True,
    )
    loc_str = format_location_display(cc, country, city, lang)
    await message.answer(t(lang, "geo_updated", loc=loc_str))
    await open_my_profile(message, state)


@router.message(EditProfileFSM.geo_label)
async def edit_profile_geo_label(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    lang = db.rec_get(user, "lang") or "ru"
    txt = (message.text or "").strip()
    if match_btn(txt, "btn_cancel") or match_btn(txt, "btn_skip"):
        return await open_my_profile(message, state)

    parsed = parse_country_city(txt)
    if not parsed:
        return await message.answer(
            t(lang, "geo_bad_format"),
            reply_markup=kb.geo_label_kb(lang, edit=True),
        )
    cc, country, city = parsed
    await db.update_user(
        user["user_id"],
        country_code=cc,
        country=country,
        city=city,
        has_geo=True,
    )
    await open_my_profile(message, state)


@router.message(EditProfileFSM.vip_country)
async def edit_vip_country(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = db.rec_get(user, "lang") or "ru"
    txt = (message.text or "").strip()
    if match_btn(txt, "btn_back") or match_btn(txt, "btn_cancel"):
        return await open_my_profile(message, state)
    chosen_code = None
    for code, labels in COUNTRY_LABELS.items():
        if txt in labels.values():
            chosen_code = code
            break
    if not chosen_code:
        return await message.answer(t(lang, "btn_vip_country"), reply_markup=kb.vip_country_kb(lang))
    val = None if chosen_code == "ALL" else chosen_code
    await db.update_user(user["user_id"], vip_filter_country=val)
    await open_my_profile(message, state)


@router.message(EditProfileFSM.change_lang)
async def switch_language(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    txt = (message.text or "").strip()
    chosen = next((code for code, label in LANG_NAMES.items() if label == txt), None)
    if not chosen:
        return await message.answer(t(db.rec_get(user, "lang") or "ru", "choose_lang"), reply_markup=kb.lang_kb())
    await db.update_user(user["user_id"], lang=chosen)
    await state.clear()
    await message.answer(
        t(chosen, "main_menu_title"),
        reply_markup=kb.main_menu_kb(chosen, user["user_id"], user["role"]),
    )


# --- Общий обработчик кнопок главного меню и профиля (включая восстановление после рестарта FSM) ---
@router.message()
async def handle_menu_and_profile_buttons(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        user = await db.ensure_user(message.from_user.id, message.from_user.username)
    if db.rec_get(user, "reg_step") != "completed":
        return await send_reg_step(message, state, user)

    lang = db.rec_get(user, "lang") or "ru"
    txt = (message.text or "").strip()
    is_vip = db.is_vip_record(user)

    # 1. Смотреть анкеты
    if match_btn(txt, "btn_m1") or txt == "1":
        await state.clear()
        return await show_next_feed_card(message, state, user)

    # 2. VIP статус
    if match_btn(txt, "btn_m4") or txt == "2":
        return await open_vip_menu(message, state, user)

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
        return await open_my_profile(message, state)

    # 5. Помощь
    if match_btn(txt, "btn_m5") or txt == "5":
        return await message.answer(t(lang, "help_text"))

    # Язык / Til
    if match_btn(txt, "btn_lang"):
        await state.set_state(EditProfileFSM.change_lang)
        return await message.answer(t(lang, "choose_lang"), reply_markup=kb.lang_kb())

    # Прямой вызов кнопок внутри "Моя анкета" (на случай сброса MemoryStorage при рестарте)
    if match_btn(txt, "btn_edit_photo"):
        await state.set_state(EditProfileFSM.photo)
        return await message.answer(t(lang, "ask_photo"), reply_markup=kb.cancel_kb(lang))

    if match_btn(txt, "btn_edit_name"):
        await state.set_state(EditProfileFSM.name)
        return await message.answer(t(lang, "ask_name"), reply_markup=kb.cancel_kb(lang))

    if match_btn(txt, "btn_edit_bio"):
        await state.set_state(EditProfileFSM.bio)
        return await message.answer(t(lang, "ask_bio"), reply_markup=kb.cancel_kb(lang))

    if match_btn(txt, "btn_edit_geo"):
        await state.set_state(EditProfileFSM.geo)
        return await message.answer(t(lang, "ask_geo"), reply_markup=kb.edit_geo_kb(lang))

    if match_btn(txt, "btn_edit_gender"):
        await state.set_state(EditProfileFSM.gender)
        return await message.answer(t(lang, "ask_gender"), reply_markup=kb.gender_kb(lang))

    if match_btn(txt, "btn_edit_target_gender"):
        await state.set_state(EditProfileFSM.target_gender)
        return await message.answer(t(lang, "ask_target_gender"), reply_markup=kb.target_gender_kb(lang))

    if match_btn(txt, "btn_reverify"):
        await state.set_state(EditProfileFSM.verify_video)
        return await message.answer(t(lang, "ask_verify_video"), reply_markup=kb.cancel_kb(lang))

    if match_btn(txt, "btn_toggle_pause"):
        new_active = not bool(db.rec_get(user, "is_active"))
        await db.update_user(user["user_id"], is_active=new_active)
        await message.answer(t(lang, "profile_resumed" if new_active else "profile_paused"))
        return await open_my_profile(message, state)

    if match_btn(txt, "btn_vip_country"):
        if not is_vip:
            return await message.answer(t(lang, "vip_only"))
        await state.set_state(EditProfileFSM.vip_country)
        return await message.answer(t(lang, "btn_vip_country"), reply_markup=kb.vip_country_kb(lang))

    await message.answer(
        t(lang, "main_menu_title"),
        reply_markup=kb.main_menu_kb(lang, user["user_id"], user["role"]),
    )
