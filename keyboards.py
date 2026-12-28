from aiogram.types import (
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    WebAppInfo,
)
import config
from locales import t, LANG_NAMES, country_label


def lang_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=LANG_NAMES["ru"]), KeyboardButton(text=LANG_NAMES["uz"])],
            [KeyboardButton(text=LANG_NAMES["kz"]), KeyboardButton(text=LANG_NAMES["kg"])],
            [KeyboardButton(text=LANG_NAMES["tm"]), KeyboardButton(text=LANG_NAMES["az"])],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def human_check_kb(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t(lang, "btn_im_human"), style="success")]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def rules_kb(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t(lang, "btn_accept_rules"), style="success")]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def cancel_kb(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t(lang, "btn_cancel"), style="danger")]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def skip_kb(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t(lang, "btn_skip"))]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def skip_cancel_kb(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t(lang, "btn_skip"))],
            [KeyboardButton(text=t(lang, "btn_cancel"), style="danger")],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def gender_kb(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[
            KeyboardButton(text=t(lang, "btn_male")),
            KeyboardButton(text=t(lang, "btn_female")),
        ]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def target_gender_kb(lang: str) -> ReplyKeyboardMarkup:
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


def geo_kb(lang: str, with_cancel: bool = False) -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton(text=t(lang, "btn_send_geo"), request_location=True, style="success")],
        [KeyboardButton(text=t(lang, "btn_skip"))],
    ]
    if with_cancel:
        rows.append([KeyboardButton(text=t(lang, "btn_cancel"), style="danger")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, one_time_keyboard=True)


def check_username_kb(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t(lang, "btn_check_username"), style="primary")]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def main_menu_kb(lang: str, user_id: int, role: str) -> ReplyKeyboardMarkup:
    rows = [
        [
            KeyboardButton(text=t(lang, "btn_m1"), style="success"),
            KeyboardButton(text=t(lang, "btn_m2")),
        ],
        [
            KeyboardButton(text=t(lang, "btn_m3")),
            KeyboardButton(text=t(lang, "btn_m4"), style="primary"),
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


def feed_kb(lang: str, is_vip: bool) -> ReplyKeyboardMarkup:
    row1 = [
        KeyboardButton(text="❤️", style="success"),
        KeyboardButton(text="💌", style="primary"),
        KeyboardButton(text="👎", style="danger"),
    ]
    row2 = []
    if is_vip:
        row2.append(KeyboardButton(text="↩️"))
    row2.append(KeyboardButton(text="⚠️"))
    row2.append(KeyboardButton(text=t(lang, "btn_stop_feed"), style="danger"))
    return ReplyKeyboardMarkup(keyboard=[row1, row2], resize_keyboard=True)


def icebreaker_kb(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t(lang, "ice1"))],
            [KeyboardButton(text=t(lang, "ice2"))],
            [KeyboardButton(text=t(lang, "ice3"))],
            [KeyboardButton(text=t(lang, "ice4"))],
            [KeyboardButton(text=t(lang, "btn_cancel"), style="danger")],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def profile_edit_kb(lang: str, is_vip: bool) -> ReplyKeyboardMarkup:
    rows = [
        [
            KeyboardButton(text=t(lang, "btn_edit_photo")),
            KeyboardButton(text=t(lang, "btn_edit_bio")),
        ],
        [
            KeyboardButton(text=t(lang, "btn_edit_geo")),
            KeyboardButton(text=t(lang, "btn_toggle_pause")),
        ],
    ]
    if is_vip:
        rows.append([KeyboardButton(text=t(lang, "btn_vip_country"), style="primary")])
    rows.append([KeyboardButton(text=t(lang, "btn_back"), style="danger")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def vip_countries_kb(lang: str) -> ReplyKeyboardMarkup:
    codes = ["RU", "UZ", "KZ", "KG", "TM", "AZ"]
    rows = [
        [KeyboardButton(text=country_label(codes[0], lang)), KeyboardButton(text=country_label(codes[1], lang))],
        [KeyboardButton(text=country_label(codes[2], lang)), KeyboardButton(text=country_label(codes[3], lang))],
        [KeyboardButton(text=country_label(codes[4], lang)), KeyboardButton(text=country_label(codes[5], lang))],
        [KeyboardButton(text=country_label("ALL", lang), style="primary")],
        [KeyboardButton(text=t(lang, "btn_cancel"), style="danger")],
    ]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, one_time_keyboard=True)


def vip_menu_kb(lang: str) -> ReplyKeyboardMarkup:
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
                KeyboardButton(text=t(lang, "btn_back"), style="danger"),
            ],
        ],
        resize_keyboard=True,
    )


def refunds_kb(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t(lang, "refund_btn"), style="primary")],
            [KeyboardButton(text=t(lang, "btn_back"), style="danger")],
        ],
        resize_keyboard=True,
    )


def admin_panel_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="📊 Статистика", style="primary"),
                KeyboardButton(text="📄 Выгрузить .txt отчёт"),
            ],
            [
                KeyboardButton(text="📢 Пиар (Рассылка)", style="primary"),
                KeyboardButton(text="🎥 Проверка анкет"),
            ],
            [
                KeyboardButton(text="🚨 Жалобы", style="danger"),
                KeyboardButton(text="🔍 Пробить анкету"),
            ],
            [
                KeyboardButton(text="🔨 Забанить", style="danger"),
                KeyboardButton(text="🕊 Разбанить", style="success"),
            ],
            [
                KeyboardButton(text="🛡 Модераторы"),
                KeyboardButton(text="👑 Выдать VIP / Сброс реф"),
            ],
            [
                KeyboardButton(text="💳 Платежи и возвраты"),
                KeyboardButton(text="🏠 Меню", style="danger"),
            ],
        ],
        resize_keyboard=True,
    )


def mod_panel_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="🎥 Проверка анкет", style="primary"),
                KeyboardButton(text="🚨 Следующая жалоба", style="danger"),
            ],
            [KeyboardButton(text="🔍 Пробить анкету")],
            [
                KeyboardButton(text="🔨 Забанить", style="danger"),
                KeyboardButton(text="🕊 Разбанить", style="success"),
            ],
            [KeyboardButton(text="🏠 Меню", style="danger")],
        ],
        resize_keyboard=True,
    )


def verify_action_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="✅ Пропустить", style="success"),
                KeyboardButton(text="🔨 Бан", style="danger"),
            ],
            [KeyboardButton(text="⬅️ Назад")],
        ],
        resize_keyboard=True,
    )


def report_action_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="🔨 Бан", style="danger"),
                KeyboardButton(text="🙈 Скрыть анкету"),
            ],
            [
                KeyboardButton(text="✅ Пропустить", style="success"),
                KeyboardButton(text="⬅️ Назад"),
            ],
        ],
        resize_keyboard=True,
    )


def mods_submenu_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="➕ Назначить модератора", style="success"),
                KeyboardButton(text="➖ Снять модератора", style="danger"),
            ],
            [
                KeyboardButton(text="📋 Список модераторов"),
                KeyboardButton(text="⬅️ Назад"),
            ],
        ],
        resize_keyboard=True,
    )


def vip_ref_submenu_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="👑 Выдать VIP вручную", style="success")],
            [KeyboardButton(text="🧹 Обнулить накрученные рефералы", style="danger")],
            [KeyboardButton(text="⬅️ Назад")],
        ],
        resize_keyboard=True,
    )


def payments_submenu_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="⏳ Список запросов возврата")],
            [KeyboardButton(text="🔍 Поиск платежей пользователя")],
            [KeyboardButton(text="💸 Оформить возврат по ID", style="danger")],
            [KeyboardButton(text="⬅️ Назад")],
        ],
        resize_keyboard=True,
    )


def broadcast_audience_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="👥 Все", style="success"),
                KeyboardButton(text="👨 Парни"),
                KeyboardButton(text="👩 Девушки"),
            ],
            [
                KeyboardButton(text="🇷🇺 ru"),
                KeyboardButton(text="🇺🇿 uz"),
                KeyboardButton(text="🇰🇿 kz"),
            ],
            [
                KeyboardButton(text="🇰🇬 kg"),
                KeyboardButton(text="🇹🇲 tm"),
                KeyboardButton(text="🇦🇿 az"),
            ],
            [KeyboardButton(text="❌ Отмена", style="danger")],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def dm_url_inline(label: str, username: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=label, url=f"https://t.me/{username.lstrip('@')}", style="primary")]]
    )


def webapp_inline(label: str, url: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=label, web_app=WebAppInfo(url=url), style="success")]]
    )


def stars_pay_inline(label: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=label, pay=True)]]
    )
