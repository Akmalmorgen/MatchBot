from datetime import datetime, timezone
from typing import Dict, Any, Optional

from aiogram import Router, F, Bot
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

import config
import db
import matchmaking
from locales import t, LANG_NAMES, match_btn, translate_text, country_label, COUNTRY_LABELS
from keyboards import (
    lang_kb,
    rules_kb,
    cancel_kb,
    skip_cancel_kb,
    gender_kb,
    target_gender_kb,
    geo_kb,
    check_username_kb,
    main_menu_kb,
    feed_kb,
    icebreaker_kb,
    profile_edit_kb,
    vip_countries_kb,
    dm_url_inline,
    webapp_inline,
)
from states import RegState, ProfileEditState, FeedState

router = Router()

LANG_BY_BUTTON = {v: k for k, v in LANG_NAMES.items()}


def online_status_line(target: Dict[str, Any], lang: str) -> str:
    last = target.get("last_active_at")
    if not last:
        return t(lang, "online_recent")
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    diff_sec = (datetime.now(timezone.utc) - last).total_seconds()
    if diff_sec <= 900:
        return t(lang, "online_now")
    if diff_sec <= 86400:
        return t(lang, "online_today")
    return t(lang, "online_recent")


def vip_badge_prefix(target: Dict[str, Any]) -> str:
    if not db.is_user_vip(target):
        return ""
    return "👑 " if target.get("gender") == "female" else "💎 "


async def format_profile_card(viewer: Dict[str, Any], target: Dict[str, Any]) -> str:
    v_lang = viewer.get("lang") or "ru"
    t_lang = target.get("lang") or "ru"
    badge = vip_badge_prefix(target)
    ver = " ☑️" if target.get("is_verified") else ""
    name = target.get("name") or "User"
    age = target.get("age") or "?"

    city_raw = target.get("city") or ""
    c_code = target.get("country_code") or config.LANG_TO_COUNTRY.get(t_lang, "RU")
    country_txt = country_label(c_code, v_lang)
    city_txt = await translate_text(city_raw, t_lang, v_lang) if city_raw else ""
    loc = f"{country_txt}, {city_txt}" if city_txt else country_txt

    bio_raw = target.get("bio") or ""
    interests_raw = target.get("interests") or ""
    bio_txt = await translate_text(bio_raw, t_lang, v_lang) if bio_raw else ""
    interests_txt = await translate_text(interests_raw, t_lang, v_lang) if interests_raw else ""

    lines = [f"<b>{badge}{name}, {age}</b>{ver}", f"📍 {loc}"]
    if bio_txt:
        lines.append(f"\n{bio_txt}")
    if interests_txt:
        lines.append(f"🎯 {interests_txt}")
    lines.append(f"\n{online_status_line(target, v_lang)}")
    return "\n".join(lines)


async def show_main_menu(message: Message, user: Dict[str, Any], text: Optional[str] = None) -> None:
    lang = user.get("lang") or "ru"
    await message.answer(
        text or t(lang, "main_menu_title"),
        reply_markup=main_menu_kb(lang, user["user_id"], user.get("role", "user")),
    )


async def resume_registration(message: Message, state: FSMContext, user: Dict[str, Any]) -> None:
    step = user.get("reg_step") or "lang_rules"
    lang = user.get("lang") or "ru"
    if step == "lang_rules":
        if not user.get("rules_accepted"):
            await state.set_state(RegState.lang)
            await message.answer(t(lang, "choose_lang"), reply_markup=lang_kb())
        else:
            await state.set_state(RegState.name)
            await message.answer(t(lang, "ask_name"))
    elif step == "name":
        await state.set_state(RegState.name)
        await message.answer(t(lang, "ask_name"))
    elif step == "age":
        await state.set_state(RegState.age)
        await message.answer(t(lang, "ask_age"))
    elif step == "gender":
        await state.set_state(RegState.gender)
        await message.answer(t(lang, "ask_gender"), reply_markup=gender_kb(lang))
    elif step == "target_gender":
        await state.set_state(RegState.target_gender)
        await message.answer(t(lang, "ask_target_gender"), reply_markup=target_gender_kb(lang))
    elif step == "photo":
        await state.set_state(RegState.photo)
        await message.answer(t(lang, "ask_photo"))
    elif step == "verify_video":
        await state.set_state(RegState.verify_video)
        await message.answer(t(lang, "ask_verify_video"))
    elif step == "bio":
        await state.set_state(RegState.bio)
        await message.answer(t(lang, "ask_bio"), reply_markup=skip_cancel_kb(lang))
    elif step == "interests":
        await state.set_state(RegState.interests)
        await message.answer(t(lang, "ask_interests"), reply_markup=skip_cancel_kb(lang))
    elif step == "geo":
        await state.set_state(RegState.geo)
        await message.answer(t(lang, "ask_geo"), reply_markup=geo_kb(lang))
    elif step == "username":
        await state.set_state(RegState.check_username)
        await message.answer(t(lang, "username_missing"), reply_markup=check_username_kb(lang))
    else:
        await state.clear()
        await show_main_menu(message, user)


async def send_next_feed_card(message: Message, state: FSMContext, user: Dict[str, Any]) -> None:
    lang = user.get("lang") or "ru"
    allowed = await db.check_and_increment_daily_view(user)
    if not allowed:
        await state.clear()
        await show_main_menu(message, user, t(lang, "daily_limit_reached"))
        return

    candidate = await matchmaking.find_next_candidate(user)
    if not candidate:
        await state.clear()
        await show_main_menu(message, user, t(lang, "feed_empty"))
        return

    await state.update_data(current_target_id=candidate["user_id"])
    await db.record_interaction(user["user_id"], candidate["user_id"], "view")
    caption = await format_profile_card(user, candidate)
    kb = feed_kb(lang, db.is_user_vip(user))
    await message.answer_photo(photo=candidate["photo_file_id"], caption=caption, reply_markup=kb)


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    parts = (message.text or "").split(maxsplit=1)
    referred_by = None
    if len(parts) == 2 and parts[1].strip():
        ref_owner = await db.get_user_by_ref_code(parts[1].strip())
        if ref_owner:
            referred_by = ref_owner["user_id"]

    user = await db.ensure_user(message.from_user.id, message.from_user.username, referred_by=referred_by)
    if user.get("reg_step") != "completed":
        await resume_registration(message, state, user)
    else:
        await state.clear()
        await show_main_menu(message, user)


@router.message(F.text.func(lambda txt: txt in ("🟢 Я человек", "🟢 Men insonman", "🟢 Мен адаммын", "🟢 Men adam", "🟢 Mən insanam")))
async def human_verified(message: Message, state: FSMContext) -> None:
    user = await db.ensure_user(message.from_user.id, message.from_user.username)
    await resume_registration(message, state, user)


# --- Language switch anytime ---
@router.message(F.text.func(lambda txt: match_btn(txt, "btn_lang")))
async def change_language_menu(message: Message, state: FSMContext) -> None:
    await state.set_state(RegState.lang)
    await message.answer(t("ru", "choose_lang"), reply_markup=lang_kb())


@router.message(RegState.lang)
async def handle_lang_choice(message: Message, state: FSMContext) -> None:
    code = LANG_BY_BUTTON.get((message.text or "").strip())
    if not code:
        await message.answer(t("ru", "choose_lang"), reply_markup=lang_kb())
        return
    user = await db.update_user(
        message.from_user.id,
        lang=code,
        country_code=config.LANG_TO_COUNTRY.get(code, "RU"),
    )
    if not user:
        user = await db.ensure_user(message.from_user.id, message.from_user.username)
        user = await db.update_user(message.from_user.id, lang=code, country_code=config.LANG_TO_COUNTRY.get(code, "RU"))
    if user.get("reg_step") == "completed":
        await state.clear()
        await show_main_menu(message, user)
    elif not user.get("rules_accepted"):
        await state.set_state(RegState.rules)
        await message.answer(t(code, "rules_text"), reply_markup=rules_kb(code))
    else:
        await resume_registration(message, state, user)


@router.message(RegState.rules)
async def handle_rules_accept(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = (user or {}).get("lang") or "ru"
    if not match_btn(message.text or "", "btn_accept_rules"):
        await message.answer(t(lang, "rules_text"), reply_markup=rules_kb(lang))
        return
    await db.update_user(message.from_user.id, rules_accepted=True, reg_step="name")
    await state.set_state(RegState.name)
    await message.answer(t(lang, "ask_name"))


@router.message(RegState.name)
async def handle_reg_name(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = (user or {}).get("lang") or "ru"
    name = (message.text or "").strip()
    if len(name) < 2 or len(name) > 30:
        await message.answer(t(lang, "ask_name"))
        return
    await db.update_user(message.from_user.id, name=name, reg_step="age")
    await state.set_state(RegState.age)
    await message.answer(t(lang, "ask_age"))


@router.message(RegState.age)
async def handle_reg_age(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = (user or {}).get("lang") or "ru"
    txt = (message.text or "").strip()
    if not txt.isdigit():
        await message.answer(t(lang, "bad_age"))
        return
    age = int(txt)
    if age < 12 or age > 35:
        await message.answer(t(lang, "bad_age"))
        return
    await db.update_user(message.from_user.id, age=age, reg_step="gender")
    await state.set_state(RegState.gender)
    await message.answer(t(lang, "ask_gender"), reply_markup=gender_kb(lang))


@router.message(RegState.gender)
async def handle_reg_gender(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = (user or {}).get("lang") or "ru"
    txt = message.text or ""
    if match_btn(txt, "btn_male"):
        gender = "male"
    elif match_btn(txt, "btn_female"):
        gender = "female"
    else:
        await message.answer(t(lang, "ask_gender"), reply_markup=gender_kb(lang))
        return
    await db.update_user(message.from_user.id, gender=gender, reg_step="target_gender")
    await state.set_state(RegState.target_gender)
    await message.answer(t(lang, "ask_target_gender"), reply_markup=target_gender_kb(lang))


@router.message(RegState.target_gender)
async def handle_reg_target_gender(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = (user or {}).get("lang") or "ru"
    txt = message.text or ""
    if match_btn(txt, "btn_target_male"):
        tg = "male"
    elif match_btn(txt, "btn_target_female"):
        tg = "female"
    elif match_btn(txt, "btn_target_all"):
        tg = "all"
    else:
        await message.answer(t(lang, "ask_target_gender"), reply_markup=target_gender_kb(lang))
        return
    await db.update_user(message.from_user.id, target_gender=tg, reg_step="photo")
    await state.set_state(RegState.photo)
    await message.answer(t(lang, "ask_photo"))


@router.message(RegState.photo)
async def handle_reg_photo(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = (user or {}).get("lang") or "ru"
    if not message.photo:
        await message.answer(t(lang, "ask_photo"))
        return
    photo = message.photo[-1]
    unique_ok = await db.is_photo_unique_available(photo.file_unique_id, message.from_user.id)
    if not unique_ok:
        await message.answer(t(lang, "photo_duplicate"))
        return
    await db.update_user(
        message.from_user.id,
        photo_file_id=photo.file_id,
        photo_unique_id=photo.file_unique_id,
        reg_step="verify_video",
    )
    await state.set_state(RegState.verify_video)
    await message.answer(t(lang, "ask_verify_video"))


@router.message(RegState.verify_video)
async def handle_reg_verify_video(message: Message, state: FSMContext, bot: Bot) -> None:
    user = await db.get_user(message.from_user.id)
    lang = (user or {}).get("lang") or "ru"
    if message.forward_origin is not None or not message.video_note:
        await message.answer(t(lang, "bad_verify_video"))
        return
    await db.update_user(
        message.from_user.id,
        verify_video_file_id=message.video_note.file_id,
        verify_status="pending",
        reg_step="bio",
    )
    staff_ids = await db.get_staff_ids()
    for sid in staff_ids:
        try:
            await bot.send_message(sid, f"🎥 Новая анкета на проверку пола/возраста! ID: <code>{message.from_user.id}</code>")
        except Exception:
            pass
    await state.set_state(RegState.bio)
    await message.answer(t(lang, "verify_queued"))
    await message.answer(t(lang, "ask_bio"), reply_markup=skip_cancel_kb(lang))


@router.message(RegState.bio)
async def handle_reg_bio(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = (user or {}).get("lang") or "ru"
    txt = (message.text or "").strip()
    bio = "" if match_btn(txt, "btn_skip") else txt[:400]
    await db.update_user(message.from_user.id, bio=bio, reg_step="interests")
    await state.set_state(RegState.interests)
    await message.answer(t(lang, "ask_interests"), reply_markup=skip_cancel_kb(lang))


@router.message(RegState.interests)
async def handle_reg_interests(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = (user or {}).get("lang") or "ru"
    txt = (message.text or "").strip()
    interests = "" if match_btn(txt, "btn_skip") else txt[:250]
    await db.update_user(message.from_user.id, interests=interests, reg_step="geo")
    await state.set_state(RegState.geo)
    await message.answer(t(lang, "ask_geo"), reply_markup=geo_kb(lang))


@router.message(RegState.geo)
async def handle_reg_geo(message: Message, state: FSMContext, bot: Bot) -> None:
    user = await db.get_user(message.from_user.id)
    lang = (user or {}).get("lang") or "ru"
    if message.location:
        await db.update_user(
            message.from_user.id,
            has_geo=True,
            latitude=message.location.latitude,
            longitude=message.location.longitude,
            reg_step="username",
        )
    elif match_btn(message.text or "", "btn_skip"):
        await db.update_user(message.from_user.id, has_geo=False, reg_step="username")
    else:
        await message.answer(t(lang, "ask_geo"), reply_markup=geo_kb(lang))
        return

    if not message.from_user.username:
        await state.set_state(RegState.check_username)
        await message.answer(t(lang, "username_missing"), reply_markup=check_username_kb(lang))
        return

    await finalize_registration(message, state, bot)


@router.message(RegState.check_username)
@router.message(F.text.func(lambda txt: match_btn(txt, "btn_check_username")))
async def handle_check_username(message: Message, state: FSMContext, bot: Bot) -> None:
    user = await db.get_user(message.from_user.id)
    lang = (user or {}).get("lang") or "ru"
    if not message.from_user.username:
        await message.answer(t(lang, "username_missing"), reply_markup=check_username_kb(lang))
        return
    await db.update_user(message.from_user.id, username=message.from_user.username)
    if user and user.get("reg_step") != "completed":
        await finalize_registration(message, state, bot)
    else:
        await state.clear()
        user = await db.get_user(message.from_user.id)
        await show_main_menu(message, user)


async def finalize_registration(message: Message, state: FSMContext, bot: Bot) -> None:
    user = await db.update_user(
        message.from_user.id,
        reg_step="completed",
        is_active=True,
        username=message.from_user.username,
    )
    reward = await db.credit_referral_if_eligible(message.from_user.id)
    if reward and reward["granted_days"] > 0:
        try:
            await bot.send_message(
                reward["referrer_id"],
                t(reward["referrer_lang"], "ref_reward", count=reward["new_count"], days=reward["granted_days"]),
            )
        except Exception:
            pass
    await state.clear()
    await show_main_menu(message, user, t(user.get("lang") or "ru", "reg_done"))


# --- Main Menu Actions ---
@router.message(F.text.func(lambda txt: match_btn(txt, "btn_m1") or (txt or "").strip() == "1"))
async def open_feed(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not user or user.get("reg_step") != "completed":
        return await resume_registration(message, state, user or await db.ensure_user(message.from_user.id, message.from_user.username))
    await state.clear()
    await send_next_feed_card(message, state, user)


@router.message(F.text.func(lambda txt: match_btn(txt, "btn_m2") or (txt or "").strip() == "2"))
async def open_my_profile(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not user or user.get("reg_step") != "completed":
        return
    await state.clear()
    card = await format_profile_card(user, user)
    kb = profile_edit_kb(user.get("lang") or "ru", db.is_user_vip(user))
    await message.answer_photo(photo=user["photo_file_id"], caption=card, reply_markup=kb)


@router.message(F.text.func(lambda txt: match_btn(txt, "btn_m3") or (txt or "").strip() == "3"))
async def open_who_liked_me(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not user or user.get("reg_step") != "completed":
        return
    lang = user.get("lang") or "ru"
    if not db.is_user_vip(user):
        await message.answer(t(lang, "vip_only"))
        return
    url = f"{config.WEBAPP_URL}/webapp"
    await message.answer(
        t(lang, "likes_open_webapp"),
        reply_markup=webapp_inline(t(lang, "btn_open_webapp"), url),
    )


@router.message(F.text.func(lambda txt: match_btn(txt, "btn_m5") or (txt or "").strip() == "5"))
async def open_help(message: Message) -> None:
    user = await db.get_user(message.from_user.id)
    lang = (user or {}).get("lang") or "ru"
    await message.answer(t(lang, "help_text"))


@router.message(F.text.func(lambda txt: match_btn(txt, "btn_back") or match_btn(txt, "btn_stop_feed")))
async def back_to_main(message: Message, state: FSMContext) -> None:
    await state.clear()
    user = await db.get_user(message.from_user.id)
    if user:
        await show_main_menu(message, user)


# --- Feed Interactions ---
@router.message(F.text == "❤️")
async def feed_like(message: Message, state: FSMContext, bot: Bot) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    data = await state.get_data()
    target_id = data.get("current_target_id")
    if target_id:
        is_match = await db.record_interaction(user["user_id"], target_id, "like")
        target = await db.get_user(target_id)
        if target:
            if is_match:
                u_lang = user.get("lang") or "ru"
                t_lang = target.get("lang") or "ru"
                if target.get("username"):
                    await message.answer(
                        t(u_lang, "match_msg", name=target.get("name"), age=target.get("age")),
                        reply_markup=dm_url_inline(t(u_lang, "btn_write_dm"), target["username"]),
                    )
                if user.get("username"):
                    try:
                        await bot.send_message(
                            target_id,
                            t(t_lang, "match_msg", name=user.get("name"), age=user.get("age")),
                            reply_markup=dm_url_inline(t(t_lang, "btn_write_dm"), user["username"]),
                        )
                    except Exception:
                        pass
            else:
                try:
                    await bot.send_message(target_id, t(target.get("lang") or "ru", "new_like_notify"))
                except Exception:
                    pass
    await send_next_feed_card(message, state, user)


@router.message(F.text == "👎")
async def feed_dislike(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    data = await state.get_data()
    target_id = data.get("current_target_id")
    if target_id:
        await db.record_interaction(user["user_id"], target_id, "skip")
    await send_next_feed_card(message, state, user)


@router.message(F.text == "↩️")
async def feed_rewind(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not user or not db.is_user_vip(user):
        return
    prev = await db.get_last_viewed_target(user["user_id"])
    if not prev:
        await send_next_feed_card(message, state, user)
        return
    await state.update_data(current_target_id=prev["user_id"])
    caption = await format_profile_card(user, prev)
    await message.answer_photo(photo=prev["photo_file_id"], caption=caption, reply_markup=feed_kb(user.get("lang") or "ru", True))


@router.message(F.text == "💌")
async def feed_superlike_start(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    data = await state.get_data()
    if not data.get("current_target_id"):
        return
    await state.set_state(FeedState.superlike)
    await message.answer(t(user.get("lang") or "ru", "superlike_prompt"), reply_markup=icebreaker_kb(user.get("lang") or "ru"))


@router.message(FeedState.superlike)
async def feed_superlike_send(message: Message, state: FSMContext, bot: Bot) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    lang = user.get("lang") or "ru"
    if match_btn(message.text or "", "btn_cancel"):
        await state.set_state(None)
        await send_next_feed_card(message, state, user)
        return

    data = await state.get_data()
    target_id = data.get("current_target_id")
    msg_text = None
    media_type = None
    media_file_id = None
    vip = db.is_user_vip(user)

    if message.voice and vip:
        media_type = "voice"
        media_file_id = message.voice.file_id
    elif message.video_note and vip:
        media_type = "video_note"
        media_file_id = message.video_note.file_id
    elif message.text:
        msg_text = message.text.strip()[:300]
    else:
        await message.answer(t(lang, "vip_only"))
        return

    if target_id:
        is_match = await db.record_interaction(
            user["user_id"], target_id, "superlike", msg_text, media_type, media_file_id
        )
        target = await db.get_user(target_id)
        if target:
            try:
                await bot.send_message(target_id, t(target.get("lang") or "ru", "new_superlike_notify"))
            except Exception:
                pass
            if is_match and target.get("username"):
                await message.answer(
                    t(lang, "match_msg", name=target.get("name"), age=target.get("age")),
                    reply_markup=dm_url_inline(t(lang, "btn_write_dm"), target["username"]),
                )

    await state.set_state(None)
    await message.answer(t(lang, "superlike_sent"))
    await send_next_feed_card(message, state, user)


@router.message(F.text == "⚠️")
async def feed_report_start(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    data = await state.get_data()
    if not data.get("current_target_id"):
        return
    await state.set_state(FeedState.report_reason)
    await message.answer(t(user.get("lang") or "ru", "report_prompt"), reply_markup=cancel_kb(user.get("lang") or "ru"))


@router.message(FeedState.report_reason)
async def feed_report_submit(message: Message, state: FSMContext, bot: Bot) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    lang = user.get("lang") or "ru"
    if match_btn(message.text or "", "btn_cancel"):
        await state.set_state(None)
        await send_next_feed_card(message, state, user)
        return
    data = await state.get_data()
    target_id = data.get("current_target_id")
    if target_id:
        cnt = await db.add_report(user["user_id"], target_id, message.text or "Жалоба")
        if cnt >= 3:
            for sid in await db.get_staff_ids():
                try:
                    await bot.send_message(sid, f"🚨 Авто-карантин! Анкета ID <code>{target_id}</code> скрыта (3+ жалобы).")
                except Exception:
                    pass
    await state.set_state(None)
    await message.answer(t(lang, "report_sent"))
    await send_next_feed_card(message, state, user)


# --- Profile Editing ---
@router.message(F.text.func(lambda txt: match_btn(txt, "btn_toggle_pause")))
async def toggle_pause(message: Message) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    new_paused = not bool(user.get("is_paused"))
    user = await db.update_user(user["user_id"], is_paused=new_paused)
    lang = user.get("lang") or "ru"
    msg = t(lang, "profile_paused") if new_paused else t(lang, "profile_resumed")
    await message.answer(msg, reply_markup=profile_edit_kb(lang, db.is_user_vip(user)))


@router.message(F.text.func(lambda txt: match_btn(txt, "btn_edit_photo")))
async def edit_photo_start(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = (user or {}).get("lang") or "ru"
    await state.set_state(ProfileEditState.photo)
    await message.answer(t(lang, "ask_photo"), reply_markup=cancel_kb(lang))


@router.message(ProfileEditState.photo)
async def edit_photo_done(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = (user or {}).get("lang") or "ru"
    if match_btn(message.text or "", "btn_cancel"):
        await state.clear()
        return await show_main_menu(message, user)
    if not message.photo:
        return await message.answer(t(lang, "ask_photo"))
    ph = message.photo[-1]
    if not await db.is_photo_unique_available(ph.file_unique_id, user["user_id"]):
        return await message.answer(t(lang, "photo_duplicate"))
    await db.update_user(user["user_id"], photo_file_id=ph.file_id, photo_unique_id=ph.file_unique_id)
    await state.clear()
    await show_main_menu(message, user, "🟢 Фото обновлено.")


@router.message(F.text.func(lambda txt: match_btn(txt, "btn_edit_bio")))
async def edit_bio_start(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = (user or {}).get("lang") or "ru"
    await state.set_state(ProfileEditState.bio)
    await message.answer(t(lang, "ask_bio"), reply_markup=cancel_kb(lang))


@router.message(ProfileEditState.bio)
async def edit_bio_done(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if match_btn(message.text or "", "btn_cancel"):
        await state.clear()
        return await show_main_menu(message, user)
    await db.update_user(user["user_id"], bio=(message.text or "")[:400])
    await state.clear()
    await show_main_menu(message, user, "🟢 Описание обновлено.")


@router.message(F.text.func(lambda txt: match_btn(txt, "btn_edit_interests")))
async def edit_interests_start(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = (user or {}).get("lang") or "ru"
    await state.set_state(ProfileEditState.interests)
    await message.answer(t(lang, "ask_interests"), reply_markup=cancel_kb(lang))


@router.message(ProfileEditState.interests)
async def edit_interests_done(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if match_btn(message.text or "", "btn_cancel"):
        await state.clear()
        return await show_main_menu(message, user)
    await db.update_user(user["user_id"], interests=(message.text or "")[:250])
    await state.clear()
    await show_main_menu(message, user, "🟢 Интересы обновлены.")


@router.message(F.text.func(lambda txt: match_btn(txt, "btn_edit_geo")))
async def edit_geo_start(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    lang = (user or {}).get("lang") or "ru"
    await state.set_state(ProfileEditState.geo)
    await message.answer(t(lang, "ask_geo"), reply_markup=geo_kb(lang))


@router.message(ProfileEditState.geo)
async def edit_geo_done(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if message.location:
        await db.update_user(user["user_id"], has_geo=True, latitude=message.location.latitude, longitude=message.location.longitude)
    await state.clear()
    await show_main_menu(message, user, "🟢 Геолокация обновлена.")


@router.message(F.text.func(lambda txt: match_btn(txt, "btn_vip_country")))
async def edit_vip_country_start(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not user or not db.is_user_vip(user):
        return await message.answer(t((user or {}).get("lang") or "ru", "vip_only"))
    lang = user.get("lang") or "ru"
    await state.set_state(ProfileEditState.vip_country)
    await message.answer("🌍", reply_markup=vip_countries_kb(lang))


@router.message(ProfileEditState.vip_country)
async def edit_vip_country_done(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    txt = (message.text or "").strip()
    if match_btn(txt, "btn_cancel"):
        await state.clear()
        return await show_main_menu(message, user)
    selected = None
    for code, mapping in COUNTRY_LABELS.items():
        if txt in mapping.values():
            selected = code
            break
    if selected:
        await db.update_user(user["user_id"], search_country=selected)
        await state.clear()
        await show_main_menu(message, user, f"🟣 {txt}")
