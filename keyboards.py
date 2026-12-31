from typing import List, Any
from aiogram.types import (
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    WebAppInfo,
)
import config
import db
from locales import t, LANG_NAMES, COUNTRY_LABELS


def lang_kb() -> ReplyKeyboardMarkup:
    codes = list(LANG_NAMES.keys())
    rows = []
    for i in range(0, len(codes), 2):
        row = [KeyboardButton(text=LANG_NAMES[c]) for c in codes[i : i + 2]]
        rows.append(row)
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, one_time_keyboard=True)


def human_check_kb(lang: str = "ru") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t(lang, "btn_im_human"), style="success")]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def rules_kb(lang: str = "ru") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t(lang, "btn_accept_rules"), style="success")]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def cancel_kb(lang: str = "ru") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t(lang, "btn_cancel"), style="danger")]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def skip_kb(lang: str = "ru") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t(lang, "btn_skip"))]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def gender_kb(lang: str = "ru") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=t(lang, "btn_male")),
                KeyboardButton(text=t(lang, "btn_female")),
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def target_gender_kb(lang: str = "ru") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=t(lang, "btn_target_male")),
                KeyboardButton(text=t(lang, "btn_target_female")),
            ],
            [KeyboardButton(text=t(lang, "btn_target_all"))],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def geo_kb(lang: str = "ru") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t(lang, "btn_send_geo"), request_location=True, style="primary")],
            [KeyboardButton(text=t(lang, "btn_skip"))],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def geo_label_kb(lang: str = "ru", *, edit: bool = False) -> ReplyKeyboardMarkup:
    buttons = [KeyboardButton(text=t(lang, "btn_skip"))]
    if edit:
        buttons.append(KeyboardButton(text=t(lang, "btn_cancel")))
    return ReplyKeyboardMarkup(
        keyboard=[buttons],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def edit_geo_kb(lang: str = "ru") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t(lang, "btn_send_geo"), request_location=True, style="primary")],
            [KeyboardButton(text=t(lang, "btn_cancel"))],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def check_username_kb(lang: str = "ru") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t(lang, "btn_check_username"), style="primary")]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def main_menu_kb(lang: str, user_id: int, role: str) -> ReplyKeyboardMarkup:
    rows = [
        [
            KeyboardButton(text=t(lang, "btn_m1"), style="success"),
            KeyboardButton(text=t(lang, "btn_m4"), style="primary"),
        ],
        [
            KeyboardButton(text=t(lang, "btn_m3")),
            KeyboardButton(text=t(lang, "btn_m2")),
        ],
        [
            KeyboardButton(text=t(lang, "btn_m5")),
            KeyboardButton(text=t(lang, "btn_lang")),
        ],
    ]
    if user_id == config.ADMIN_ID:
        rows.append([KeyboardButton(text=t(lang, "btn_admin"), style="danger")])
    elif role == "moderator":
        rows.append([KeyboardButton(text=t(lang, "btn_mod"), style="primary")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def feed_kb(lang: str = "ru", is_vip: bool = False) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=t(lang, "btn_like"), style="success"),
                KeyboardButton(text=t(lang, "btn_superlike"), style="primary"),
                KeyboardButton(text=t(lang, "btn_dislike")),
            ],
            [
                KeyboardButton(text=t(lang, "btn_rewind")),
                KeyboardButton(text=t(lang, "btn_report")),
                KeyboardButton(text=t(lang, "btn_stop_feed")),
            ],
        ],
        resize_keyboard=True,
    )


def superlike_kb(lang: str = "ru") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t(lang, "ice1")), KeyboardButton(text=t(lang, "ice2"))],
            [KeyboardButton(text=t(lang, "ice3")), KeyboardButton(text=t(lang, "ice4"))],
            [KeyboardButton(text=t(lang, "btn_cancel"), style="danger")],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def profile_kb(lang: str = "ru", is_vip: bool = False) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=t(lang, "btn_edit_name")),
                KeyboardButton(text=t(lang, "btn_edit_photo")),
            ],
            [
                KeyboardButton(text=t(lang, "btn_edit_bio")),
                KeyboardButton(text=t(lang, "btn_edit_geo")),
            ],
            [
                KeyboardButton(text=t(lang, "btn_edit_gender")),
                KeyboardButton(text=t(lang, "btn_edit_target_gender")),
            ],
            [
                KeyboardButton(text=t(lang, "btn_reverify")),
                KeyboardButton(text=t(lang, "btn_toggle_pause")),
            ],
            [
                KeyboardButton(text=t(lang, "btn_vip_country")),
                KeyboardButton(text=t(lang, "btn_stop_feed")),
            ],
        ],
        resize_keyboard=True,
    )


def verify_draft_inline(lang: str, request_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t(lang, "verify_btn_submit"), callback_data=f"verify_submit:{request_id}")],
            [InlineKeyboardButton(text=t(lang, "verify_btn_retake"), callback_data=f"verify_retake:{request_id}")],
        ]
    )


def vip_country_kb(lang: str = "ru") -> ReplyKeyboardMarkup:
    codes = ["RU", "UZ", "KZ", "KG", "TM", "AZ", "ALL"]
    rows = []
    for i in range(0, len(codes), 2):
        row = [
            KeyboardButton(text=COUNTRY_LABELS[c].get(lang, COUNTRY_LABELS[c]["ru"]))
            for c in codes[i : i + 2]
        ]
        rows.append(row)
    rows.append([KeyboardButton(text=t(lang, "btn_back"))])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, one_time_keyboard=True)


def vip_menu_kb(lang: str = "ru", *args: Any, **kwargs: Any) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t(lang, "btn_vip_ref"), style="success")],
            [
                KeyboardButton(text=t(lang, "btn_vip_w")),
                KeyboardButton(text=t(lang, "btn_vip_m")),
            ],
            [
                KeyboardButton(text=t(lang, "btn_vip_q")),
                KeyboardButton(text=t(lang, "btn_vip_y")),
            ],
            [KeyboardButton(text=t(lang, "btn_vip_f"), style="primary")],
            [
                KeyboardButton(text=t(lang, "btn_vip_refunds")),
                KeyboardButton(text=t(lang, "btn_stop_feed")),
            ],
        ],
        resize_keyboard=True,
    )


def stars_pay_inline(lang: str = "ru", amount: int = 0, *args: Any, **kwargs: Any) -> InlineKeyboardMarkup:
    label = t(lang, "btn_pay_stars", amount=amount) if amount else t(lang, "btn_pay_stars_short")
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=label, pay=True)]]
    )


def refunds_kb(*args: Any, **kwargs: Any) -> InlineKeyboardMarkup:
    lang = kwargs.get("lang", "ru")
    rows: List[Any] = list(kwargs.get("rows", []))
    for a in args:
        if isinstance(a, str):
            lang = a
        elif isinstance(a, (list, tuple)):
            rows = list(a)
    buttons = []
    for r in rows:
        pid = db.rec_get(r, "id", r)
        tariff = db.rec_get(r, "tariff", "")
        amount = db.rec_get(r, "amount", "")
        txt = f"{t(lang, 'refund_btn')} #{pid} ({tariff} — {amount}⭐)" if tariff else f"{t(lang, 'refund_btn')} #{pid}"
        buttons.append([InlineKeyboardButton(text=txt, callback_data=f"refund:{pid}")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def admin_refund_inline(payment_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Вернуть Stars", callback_data=f"adm_refund_ok:{payment_id}"),
                InlineKeyboardButton(text="❌ Отклонить", callback_data=f"adm_refund_no:{payment_id}"),
            ]
        ]
    )


def contact_admin_inline(lang: str = "ru") -> InlineKeyboardMarkup:
    if config.ADMIN_USERNAME:
        url = f"https://t.me/{config.ADMIN_USERNAME.lstrip('@')}"
    else:
        url = f"tg://user?id={config.ADMIN_ID}"
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=t(lang, "btn_contact_admin"), url=url)]]
    )


def webapp_inline_kb(lang: str = "ru", url: str = "") -> InlineKeyboardMarkup:
    target_url = url or (f"{config.WEBAPP_URL}/webapp" if config.WEBAPP_URL else "")
    if target_url.startswith("https://"):
        btn = InlineKeyboardButton(text=t(lang, "btn_open_webapp"), web_app=WebAppInfo(url=target_url))
    else:
        btn = InlineKeyboardButton(text=t(lang, "btn_open_webapp"), callback_data="open_likes_fallback")
    return InlineKeyboardMarkup(inline_keyboard=[[btn]])


def dm_url_inline(*args: Any, **kwargs: Any) -> InlineKeyboardMarkup:
    lang = kwargs.get("lang", "ru")
    username = kwargs.get("username")
    user_id = kwargs.get("user_id")
    url = kwargs.get("url")

    for a in args:
        if isinstance(a, int):
            user_id = a
        elif isinstance(a, str):
            if a.startswith(("http://", "https://", "tg://")):
                url = a
            elif a in ("ru", "uz", "kz", "kg", "tm", "az"):
                lang = a
            elif " " not in a and not any(ch in a for ch in ("👑", "💬", "✉️")):
                username = a

    if not url:
        if username:
            url = f"https://t.me/{username.lstrip('@')}"
        elif user_id:
            url = f"tg://user?id={user_id}"
        else:
            url = f"tg://user?id={config.ADMIN_ID}"

    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=t(lang, "btn_write_dm"), url=url)]]
    )


write_dm_inline_kb = dm_url_inline
webapp_kb = webapp_inline_kb
pay_stars_inline = stars_pay_inline
admin_contact_inline = contact_admin_inline


# --- Клавиатуры админа и модератора ---
def admin_panel_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📊 Статистика"), KeyboardButton(text="📄 Выгрузить .txt отчёт")],
            [KeyboardButton(text="🎥 Проверка анкет"), KeyboardButton(text="🚨 Жалобы")],
            [KeyboardButton(text="🔍 Пробить анкету"), KeyboardButton(text="🔨 Забанить")],
            [KeyboardButton(text="🕊 Разбанить"), KeyboardButton(text="🛡 Модераторы")],
            [KeyboardButton(text="👑 Выдать VIP / Сброс реф"), KeyboardButton(text="📢 Пиар (Рассылка)")],
            [KeyboardButton(text="💳 Платежи и возвраты"), KeyboardButton(text="🏠 Меню")],
        ],
        resize_keyboard=True,
    )


def mod_panel_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🎥 Проверка анкет"), KeyboardButton(text="🚨 Жалобы")],
            [KeyboardButton(text="🔍 Пробить анкету"), KeyboardButton(text="🔨 Забанить")],
            [KeyboardButton(text="🕊 Разбанить"), KeyboardButton(text="🏠 Меню")],
        ],
        resize_keyboard=True,
    )


def verify_action_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="✅ Одобрить", style="success"), KeyboardButton(text="❌ Отклонить")],
            [KeyboardButton(text="🔨 Бан", style="danger"), KeyboardButton(text="⬅️ Назад")],
        ],
        resize_keyboard=True,
    )


def report_action_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🔨 Бан", style="danger"), KeyboardButton(text="🙈 Скрыть анкету")],
            [KeyboardButton(text="✅ Пропустить", style="success"), KeyboardButton(text="⬅️ Назад")],
        ],
        resize_keyboard=True,
    )


def mods_submenu_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="➕ Назначить модератора"), KeyboardButton(text="➖ Снять модератора")],
            [KeyboardButton(text="📋 Список модераторов"), KeyboardButton(text="⬅️ Назад")],
        ],
        resize_keyboard=True,
    )


def vip_ref_submenu_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="👑 Выдать VIP вручную")],
            [KeyboardButton(text="🧹 Обнулить накрученные рефералы")],
            [KeyboardButton(text="⬅️ Назад")],
        ],
        resize_keyboard=True,
    )


def broadcast_audience_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="👥 Все"), KeyboardButton(text="👨 Парни"), KeyboardButton(text="👩 Девушки")],
            [KeyboardButton(text="🇷🇺 ru"), KeyboardButton(text="🇺🇿 uz"), KeyboardButton(text="🇰🇿 kz")],
            [KeyboardButton(text="🇰🇬 kg"), KeyboardButton(text="🇹🇲 tm"), KeyboardButton(text="🇦🇿 az")],
            [KeyboardButton(text="❌ Отмена", style="danger")],
        ],
        resize_keyboard=True,
    )


def payments_submenu_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="⏳ Список запросов возврата")],
            [KeyboardButton(text="🔍 Поиск платежей пользователя")],
            [KeyboardButton(text="💸 Оформить возврат по ID")],
            [KeyboardButton(text="⬅️ Назад")],
        ],
        resize_keyboard=True,
    )
