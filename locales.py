import asyncio
from typing import Dict, Any, List
from deep_translator import GoogleTranslator
import db

GT_LANG_MAP = {
    "ru": "ru",
    "uz": "uz",
    "kz": "kk",
    "kg": "ky",
    "tm": "tk",
    "az": "az",
}

LANG_NAMES = {
    "ru": "🇷🇺 Русский",
    "uz": "🇺🇿 O‘zbekcha",
    "kz": "🇰🇿 Қазақша",
    "kg": "🇰🇬 Кыргызча",
    "tm": "🇹🇲 Türkmençe",
    "az": "🇦🇿 Azərbaycan",
}

COUNTRY_LABELS = {
    "RU": {"ru": "🇷🇺 Россия", "uz": "🇷🇺 Rossiya", "kz": "🇷🇺 Ресей", "kg": "🇷🇺 Орусия", "tm": "🇷🇺 Russiýa", "az": "🇷🇺 Rusiya"},
    "UZ": {"ru": "🇺🇿 Узбекистан", "uz": "🇺🇿 O‘zbekiston", "kz": "🇺🇿 Өзбекстан", "kg": "🇺🇿 Өзбекстан", "tm": "🇺🇿 Özbegistan", "az": "🇺🇿 Özbəkistan"},
    "KZ": {"ru": "🇰🇿 Казахстан", "uz": "🇰🇿 Qozog‘iston", "kz": "🇰🇿 Қазақстан", "kg": "🇰🇿 Казакстан", "tm": "🇰🇿 Gazagystan", "az": "🇰🇿 Qazaxıstan"},
    "KG": {"ru": "🇰🇬 Кыргызстан", "uz": "🇰🇬 Qirg‘iziston", "kz": "🇰🇬 Қырғызстан", "kg": "🇰🇬 Кыргызстан", "tm": "🇰🇬 Gyrgyzystan", "az": "🇰🇬 Qırğızıstan"},
    "TM": {"ru": "🇹🇲 Туркменистан", "uz": "🇹🇲 Turkmaniston", "kz": "🇹🇲 Түрікменстан", "kg": "🇹🇲 Түркмөнстан", "tm": "🇹🇲 Türkmenistan", "az": "🇹🇲 Türkmənistan"},
    "AZ": {"ru": "🇦🇿 Азербайджан", "uz": "🇦🇿 Ozarbayjon", "kz": "🇦🇿 Әзербайжан", "kg": "🇦🇿 Азербайжан", "tm": "🇦🇿 Azerbaýjan", "az": "🇦🇿 Azərbaycan"},
    "ALL": {"ru": "🌍 Все 6 стран", "uz": "🌍 Barcha 6 mamlakat", "kz": "🌍 Барлық 6 ел", "kg": "🌍 Баары 6 өлкө", "tm": "🌍 Ähli 6 ýurt", "az": "🌍 Bütün 6 ölkə"},
}

STRINGS: Dict[str, Dict[str, str]] = {
    "ru": {
        "welcome_new": "✨ <b>Добро пожаловать!</b>\nРады видеть тебя здесь — давай знакомиться и находить своих людей.\n\n🌐 Выбери удобный язык:",
        "welcome_back": "👋 С возвращением, <b>{name}</b>!\nВыбирай действие в меню:",
        "choose_lang": "🌐 Выберите язык:",
        "rules_text": "📜 <b>Правила сообщества:</b>\nЗапрещены: 18+/NSFW материалы, спам, мошенничество, чужие фото, ложный пол или возраст (строго 12–35 лет).\nНажмите кнопку ниже, чтобы принять правила.",
        "btn_accept_rules": "✅ Принимаю правила",
        "btn_cancel": "❌ Отмена",
        "btn_skip": "⏭ Пропустить",
        "btn_back": "⬅️ Назад",
        "btn_im_human": "✅ Я человек",
        "anti_raid_prompt": "🛡 Включена защита от спама. Нажмите «✅ Я человек», чтобы продолжить.",
        "ask_name": "✏️ Как вас зовут? (2–30 символов):",
        "ask_age": "🎂 Укажите ваш возраст (строго от 12 до 35 лет):",
        "bad_age": "⚠️ Возраст должен быть числом от 12 до 35.",
        "ask_gender": "👤 Укажите ваш пол:",
        "btn_male": "👨 Парень",
        "btn_female": "👩 Девушка",
        "ask_target_gender": "🔍 Кого вы ищете?",
        "btn_target_male": "👨 Парней",
        "btn_target_female": "👩 Девушек",
        "btn_target_all": "👥 Всех",
        "ask_photo": "📸 Отправьте ваше чёткое фото лица (1 фото):",
        "photo_duplicate": "⚠️ Это фото уже используется в другом аккаунте. Загрузите своё уникальное фото.",
        "ask_verify_video": "🎥 Запишите <b>круглое видео (video_note)</b> прямо с камеры телефона (3–5 сек, помашите рукой) для проверки пола и возраста.\n⚠️ Пересланные видео не принимаются.",
        "bad_verify_video": "⚠️ Нужно записать <b>живое круглое видео</b> с камеры (не пересланное и не файл).",
        "verify_queued": "⏳ Видео отправлено на проверку! Пока мы проверяем, завершите анкету.",
        "ask_bio": "📝 Расскажите о себе и ваших интересах (до 400 символов, или нажмите «⏭ Пропустить»):",
        "bio_too_long": "⚠️ Максимум 400 символов (сейчас {count}). Сократите текст и отправьте снова:",
        "btn_send_geo": "📍 Отправить геопозицию",
        "ask_geo": "📍 Включите геолокацию на телефоне и нажмите кнопку ниже.\nИли напишите вашу <b>страну и город</b> через запятую (например: <code>Страна, Город</code>):",
        "geo_bad_format": "⚠️ Напишите страну и город через запятую (например: <code>Страна, Город</code>):",
        "geo_updated": "✅ Локация сохранена: <b>{loc}</b>",
        "geo_saved": "✅ Геопозиция сохранена и будет использоваться для подбора анкет.",
        "geo_name_prompt": "📍 Координаты сохранены. Чтобы показать город и страну в анкете, напишите их через запятую. Координаты остаются в боте и не отправляются внешним сервисам. Или нажмите «⏭ Пропустить».",
        "geo_location": "по геопозиции",
        "username_missing": "⚠️ Для взаимных знакомств нужен открытый <b>@username</b> в Telegram.\nУстановите его в Настройках Telegram и нажмите кнопку ниже:",
        "btn_check_username": "🔄 Проверить username",
        "reg_done": "🎉 Анкета готова! Добро пожаловать в ленту знакомств.",
        "main_menu_title": "🏠 Главное меню:",
        "btn_m1": "🔥 1. Смотреть анкеты",
        "btn_m4": "👑 2. VIP статус",
        "btn_m3": "❤️ 3. Кто меня лайкнул",
        "btn_m2": "👤 4. Моя анкета",
        "btn_m5": "📖 5. Помощь",
        "btn_lang": "🌐 Язык / Til",
        "btn_admin": "👑 Админ-панель",
        "btn_mod": "🛡 Панель модератора",
        "btn_like": "❤️",
        "btn_superlike": "💌",
        "btn_dislike": "👎",
        "btn_rewind": "↩️",
        "btn_report": "⚠️",
        "btn_stop_feed": "🏠 Меню",
        "ice1": "🎵 Какой твой любимый трек?",
        "ice2": "☕️ Гулять или в кофейню?",
        "ice3": "✨ Оцени мой вайб от 1 до 10",
        "ice4": "🎬 Посоветуй крутой фильм",
        "superlike_prompt": "💌 Выберите быстрый вопрос или напишите своё сообщение (VIP может отправить голос, аудиофайл или кружочек):",
        "bad_superlike_media": "⚠️ Отправьте текст, голосовое сообщение, аудиофайл или видеокружок.",
        "superlike_sent": "💌 Сообщение отправлено!",
        "feed_empty": "😔 Анкеты по вашему фильтру пока закончились. Попробуйте позже.",
        "daily_limit_reached": "⏳ Дневной лимит просмотров исчерпан. Оформите 👑 VIP для безлимита!",
        "online_now": "🟢 В сети",
        "online_today": "🟡 Был(а) сегодня",
        "online_recent": "⚪ Был(а) недавно",
        "match_msg": "🎉 <b>Взаимная симпатия!</b>\nВы понравились друг другу с <b>{name}, {age}</b>!\nНажмите кнопку ниже, чтобы написать:",
        "btn_write_dm": "💬 Написать в ЛС",
        "new_like_notify": "❤️ Кто-то лайкнул вашу анкету! Если не встретите его в ленте в течение 3 часов, лайк появится в «❤️ 3. Кто меня лайкнул» (VIP).",
        "new_superlike_notify": "💌 Вам пришло сообщение с лайком!",
        "report_prompt": "⚠️ Опишите причину жалобы:",
        "report_sent": "✅ Жалоба отправлена модераторам.",
        "profile_paused": "⏸ Ваша анкета на паузе.",
        "profile_resumed": "▶️ Ваша анкета снова активна!",
        "btn_edit_name": "✏️ Имя",
        "btn_edit_photo": "📸 Фото",
        "btn_edit_bio": "📝 О себе / Интересы",
        "btn_edit_geo": "📍 Страна и город",
        "btn_edit_target_gender": "🔍 Кого искать",
        "btn_edit_gender": "👤 Пол",
        "btn_toggle_pause": "⏸ Пауза / Активна",
        "btn_vip_country": "🌍 Страна поиска (VIP)",
        "vip_only": "👑 Эта функция доступна только с VIP-статусом!",
        "likes_open_webapp": "📱 Откройте Mini App, чтобы увидеть всех, кто вас лайкнул:",
        "btn_open_webapp": "📱 Кто меня лайкнул",
        "vip_menu_title": "👑 <b>VIP-статус</b>\nПреимущества для всех (парней и девушек):\n• Поиск по интересам и хобби\n• Mini App «Кто меня лайкнул» (фото, перевод, аудио/видео)\n• Голосовые и видео-кружки в 💌\n• Топ-выдача в ленте\n• Поиск по всем 6 странам без языкового барьера\n• Безлимитные просмотры и ↩️ Назад\n\nЗначок: 👑 для девушек, 💎 для парней.\nСтатус: <b>{status}</b>",
        "btn_vip_ref": "🎁 Пробник (За друзей)",
        "btn_vip_w": "⭐ 1 неделя — 60 зв",
        "btn_vip_m": "⭐ 1 месяц — 120 зв",
        "btn_vip_q": "⭐ 3 месяца — 280 зв",
        "btn_vip_y": "⭐ 1 год — 450 зв",
        "btn_vip_f": "💎 Навсегда — 1000 зв",
        "btn_vip_refunds": "↩️ Возврат звёзд",
        "ref_info": "🎁 <b>Приглашайте друзей — 10 друзей = 7 дней VIP!</b>\n(20 = 14 дней, 30 = 21 день и т.д.)\n\nВаша ссылка:\n<code>{link}</code>\n\nЗасчитано: <b>{count}</b> (нужен завершённый профиль с уникальным фото).",
        "ref_reward": "🎉 Поздравляем! Вы пригласили {count} друзей и получили +{days} дн. VIP!",
        "vip_granted": "🎉 VIP успешно активирован! Спасибо за поддержку.",
        "refund_empty": "У вас пока нет покупок за Telegram Stars.",
        "refund_not_eligible": "Этот платёж уже обработан или срок возврата истёк.",
        "refund_btn": "💸 Запросить возврат",
        "refund_requested": "⏳ Запрос на возврат отправлен. Свяжитесь с администратором:",
        "btn_contact_admin": "👑 Написать админу",
        "help_text": (
            "📖 <b>Подробная помощь по боту</b>\n\n"
            "<b>🏠 Кнопки главного меню:</b>\n\n"
            "🔥 <b>1. Смотреть анкеты</b>\n"
            "└ Открывает ленту знакомств по вашим фильтрам.\n"
            "└ Кнопки под каждой анкетой:\n"
            "   ❤️ — поставить лайк\n"
            "   💌 — отправить супер-лайк с текстом (для VIP — голос или кружок)\n"
            "   👎 — пропустить анкету\n"
            "   ↩️ — вернуть прошлую анкету (VIP)\n"
            "   ⚠️ — отправить жалобу модераторам\n"
            "   🏠 — вернуться в главное меню\n\n"
            "👑 <b>2. VIP статус</b>\n"
            "└ Открывает привилегии и тарифы:\n"
            "   • Безлимитные просмотры анкет в день\n"
            "   • Доступ к разделу «Кто меня лайкнул»\n"
            "   • Поиск по всем 6 странам без языкового барьера\n"
            "   • Голосовые и видео-кружки в 💌\n"
            "   • Приоритет в топе ленты и значок 👑 / 💎\n"
            "   • Бесплатный VIP: <b>10 друзей = 7 дней VIP</b> по вашей ссылке\n"
            "   • Возврат Telegram Stars доступен в течение 48 часов\n\n"
            "❤️ <b>3. Кто меня лайкнул</b>\n"
            "└ Открывает Mini App со списком всех, кому вы понравились (VIP).\n"
            "└ Внутри видны фото, сообщения с переводом и кнопка ответа.\n\n"
            "👤 <b>4. Моя анкета</b>\n"
            "└ Просмотр и редактирование вашего профиля:\n"
            "   📸 <b>Фото</b> — заменить основное фото\n"
            "   📝 <b>О себе / Интересы</b> — обновить описание (до 400 символов)\n"
            "   📍 <b>Страна и город</b> — указать страну и город вручную\n"
            "   ⏸ <b>Пауза / Активна</b> — скрыть или вернуть анкету в поиск\n"
            "   🌍 <b>Страна поиска</b> — выбрать страну выдачи (VIP)\n\n"
            "📖 <b>5. Помощь</b>\n"
            "└ Полная инструкция по всем кнопкам и возможностям бота.\n\n"
            "🌐 <b>Язык / Til</b>\n"
            "└ Переключение языка меню и автоперевода (RU, UZ, KZ, KG, TM, AZ).\n\n"
            "<b>🛡 Правила и безопасность:</b>\n"
            "• Возрастные группы <b>12–17</b> и <b>18–35</b> полностью разделены.\n"
            "• Живая проверка видео-кружком выдаёт галочку <b>☑️</b>.\n"
            "• При взаимном лайке оба получают кнопку для перехода в ЛС."
        ),
        "banned_msg": "🚫 Ваш аккаунт заблокирован.\nСрок: <b>{until}</b>\nПричина: {reason}",
        "perm_banned": "навсегда",
        "nudge_msg": "👋 Загляните в ленту знакомств, чтобы посмотреть анкеты.",
    },
    "uz": {
        "welcome_new": "✨ <b>Xush kelibsiz!</b>\nSizni bu yerda ko‘rganimizdan xursandmiz — keling tanishamiz va yangi do‘stlar topamiz.\n\n🌐 Qulay tilni tanlang:",
        "welcome_back": "👋 Qaytganingiz bilan, <b>{name}</b>!\nMenyudan kerakli bo‘limni tanlang:",
        "choose_lang": "🌐 Tilni tanlang:",
        "rules_text": "📜 <b>Hamjamiyat qoidalari:</b>\nTaqiqlanadi: 18+/NSFW, spam, firibgarlik, begona rasmlar, soxta jins yoki yosh (qat'iy 12–35 yosh).\nDavom etish uchun quyidagi tugmani bosing.",
        "btn_accept_rules": "✅ Qoidalarni qabul qilaman",
        "btn_cancel": "❌ Bekor qilish",
        "btn_skip": "⏭ O‘tkazib yuborish",
        "btn_back": "⬅️ Orqaga",
        "btn_im_human": "✅ Men insonman",
        "anti_raid_prompt": "🛡 Spamdan himoya yoqildi. Davom etish uchun «✅ Men insonman» tugmasini bosing.",
        "ask_name": "✏️ Ismingiz nima? (2–30 belgi):",
        "ask_age": "🎂 Yoshingizni kiriting (qat'iy 12 dan 35 gacha):",
        "bad_age": "⚠️ Yosh 12 dan 35 gacha bo‘lgan son bo‘lishi kerak.",
        "ask_gender": "👤 Jinsingizni tanlang:",
        "btn_male": "👨 Yigit",
        "btn_female": "👩 Qiz",
        "ask_target_gender": "🔍 Kimni qidiryapsiz?",
        "btn_target_male": "👨 Yigitlar",
        "btn_target_female": "👩 Qizlar",
        "btn_target_all": "👥 Hamma",
        "ask_photo": "📸 Yuzingiz aniq ko‘ringan 1 ta rasm yuboring:",
        "photo_duplicate": "⚠️ Bu rasm boshqa akkauntda ishlatilgan. O‘zingizning yangi rasmingizni yuboring.",
        "ask_verify_video": "🎥 Jins va yoshni tasdiqlash uchun telefon kamerasidan <b>dumaloq video (video_note)</b> yozib yuboring (3–5 soniya, qo‘l silkiting).\n⚠️ Uzatilgan videolar qabul qilinmaydi.",
        "bad_verify_video": "⚠️ Kameradan yozilgan <b>jonli dumaloq video</b> kerak (uzatilgan emas).",
        "verify_queued": "⏳ Video tekshiruvga yuborildi! Ungacha anketani yakunlang.",
        "btn_send_geo": "📍 Geolokatsiyani yuborish",
        "ask_bio": "📝 O‘zingiz va qiziqishlaringiz haqida yozing (400 belgigacha, yoki «⏭ O‘tkazib yuborish»):",
        "bio_too_long": "⚠️ Maksimum 400 belgi (hozir {count}). Qisqartirib qayta yuboring:",
        "ask_geo": "📍 Telefonda geolokatsiyani yoqing va pastdagi tugmani bosing.\nYoki <b>mamlakat va shahringizni</b> vergul bilan yozing (masalan: <code>Davlat, Shahar</code>):",
        "geo_bad_format": "⚠️ Mamlakat va shaharni vergul bilan yozing (masalan: <code>Davlat, Shahar</code>):",
        "geo_updated": "✅ Manzil saqlandi: <b>{loc}</b>",
        "geo_saved": "✅ Geolokatsiya saqlandi va anketalarni tanlashda ishlatiladi.",
        "geo_name_prompt": "📍 Geolokatsiya saqlandi. Anketada mamlakat va shaharni ko‘rsatish uchun ularni vergul bilan yozing. Koordinatalar botda qoladi va tashqi xizmatlarga yuborilmaydi. Yoki «⏭ O‘tkazib yuborish» tugmasini bosing.",
        "geo_location": "geolokatsiya bo‘yicha",
        "username_missing": "⚠️ O‘zaro tanishuv uchun Telegramda <b>@username</b> bo‘lishi shart.\nUni sozlamalarda yoqing va tugmani bosing:",
        "btn_check_username": "🔄 Username tekshirish",
        "reg_done": "🎉 Anketa tayyor! Tanishuv lentasiga xush kelibsiz.",
        "main_menu_title": "🏠 Asosiy menyu:",
        "btn_m1": "🔥 1. Anketalarni ko‘rish",
        "btn_m4": "👑 2. VIP status",
        "btn_m3": "❤️ 3. Kim menga layk bosdi",
        "btn_m2": "👤 4. Mening anketam",
        "btn_m5": "📖 5. Yordam",
        "btn_lang": "🌐 Язык / Til",
        "btn_admin": "👑 Admin-panel",
        "btn_mod": "🛡 Moderator paneli",
        "btn_like": "❤️",
        "btn_superlike": "💌",
        "btn_dislike": "👎",
        "btn_rewind": "↩️",
        "btn_report": "⚠️",
        "btn_stop_feed": "🏠 Menyu",
        "ice1": "🎵 Sevimli qo‘shig‘ingiz qaysi?",
        "ice2": "☕️ Sayr qilishmi yoki kofe?",
        "ice3": "✨ Vaybimni 1 dan 10 gacha baholang",
        "ice4": "🎬 Zo‘r film tavsiya qiling",
        "superlike_prompt": "💌 Tezkor savolni tanlang yoki xabar yozing (VIP ovoz, audio fayl yoki dumaloq video yuborishi mumkin):",
        "bad_superlike_media": "⚠️ Matn, ovozli xabar, audio fayl yoki dumaloq video yuboring.",
        "superlike_sent": "💌 Xabar yuborildi!",
        "feed_empty": "😔 Hozircha yangi anketalar tugadi. Keyinroq urinib ko‘ring.",
        "daily_limit_reached": "⏳ Kunlik ko‘rish limiti tugadi. Cheksiz ko‘rish uchun 👑 VIP oling!",
        "online_now": "🟢 Onlayn",
        "online_today": "🟡 Bugun kirgan",
        "online_recent": "⚪ Yaqinda kirgan",
        "match_msg": "🎉 <b>O‘zaro moslik!</b>\nSiz <b>{name}, {age}</b> bilan bir-biringizga yoqdingiz!\nYozish uchun tugmani bosing:",
        "btn_write_dm": "💬 Lichkaga yozish",
        "new_like_notify": "❤️ Kimdir sizga layk bosdi! Uni 3 soat ichida lentada ko‘rmasangiz, layk «❤️ 3. Kim menga layk bosdi» (VIP) bo‘limida ko‘rinadi.",
        "new_superlike_notify": "💌 Sizga layk bilan xabar keldi!",
        "report_prompt": "⚠️ Shikoyat sababini yozing:",
        "report_sent": "✅ Shikoyat moderatorlarga yuborildi.",
        "profile_paused": "⏸ Anketangiz pauzaga qo‘yildi.",
        "profile_resumed": "▶️ Anketangiz yana faol!",
        "btn_edit_name": "✏️ Ism",
        "btn_edit_photo": "📸 Rasm",
        "btn_edit_bio": "📝 O‘zim / Qiziqishlar",
        "btn_edit_geo": "📍 Mamlakat va shahar",
        "btn_edit_target_gender": "🔍 Kimni izlash",
        "btn_edit_gender": "👤 Jins",
        "btn_toggle_pause": "⏸ Pauza / Faol",
        "btn_vip_country": "🌍 Qidiruv davlati (VIP)",
        "vip_only": "👑 Bu funksiya faqat VIP foydalanuvchilar uchun!",
        "likes_open_webapp": "📱 Sizga layk bosganlarni ko‘rish uchun Mini App oching:",
        "btn_open_webapp": "📱 Kim menga layk bosdi",
        "vip_menu_title": "👑 <b>VIP status</b>\nImkoniyatlar (yigit va qizlar uchun):\n• Qiziqishlar bo‘yicha qidiruv\n• Mini App «Kim menga layk bosdi»\n• Ovozli va dumaloq video 💌\n• Lentada yuqori o‘rin\n• 6 ta davlat bo‘ylab qidiruv\n• Cheksiz ko‘rish va ↩️ Orqaga\n\nNishon: 👑 qizlar, 💎 yigitlar.\nStatus: <b>{status}</b>",
        "btn_vip_ref": "🎁 Sinov (Do‘stlar uchun)",
        "btn_vip_w": "⭐ 1 hafta — 60 yulduz",
        "btn_vip_m": "⭐ 1 oy — 120 yulduz",
        "btn_vip_q": "⭐ 3 oy — 280 yulduz",
        "btn_vip_y": "⭐ 1 yil — 450 yulduz",
        "btn_vip_f": "💎 Umrbod — 1000 yulduz",
        "btn_vip_refunds": "↩️ Yulduzlarni qaytarish",
        "ref_info": "🎁 <b>10 do‘st = 7 kun VIP!</b>\n\nSizning havolangiz:\n<code>{link}</code>\n\nHisoblangan: <b>{count}</b>",
        "ref_reward": "🎉 Tabriklaymiz! {count} do‘st uchun +{days} kun VIP berildi!",
        "vip_granted": "🎉 VIP muvaffaqiyatli faollashtirildi!",
        "refund_empty": "Sizda hozircha Telegram Stars xaridlari yo‘q.",
        "refund_not_eligible": "Bu to‘lov allaqachon ko‘rib chiqilgan yoki qaytarish muddati tugagan.",
        "refund_btn": "💸 Qaytarishni so‘rash",
        "refund_requested": "⏳ Qaytarish so‘rovi yuborildi. Admin bilan bog‘laning:",
        "btn_contact_admin": "👑 Adminga yozish",
        "help_text": (
            "📖 <b>Bot bo‘yicha to‘liq qo‘llanma</b>\n\n"
            "<b>🏠 Asosiy menyu tugmalari:</b>\n\n"
            "🔥 <b>1. Anketalarni ko‘rish</b>\n"
            "└ Tanishuv lentasini ochadi.\n"
            "└ Har bir anketa ostidagi tugmalar:\n"
            "   ❤️ — layk bosish\n"
            "   💌 — matnli super-layk (VIP uchun ovoz/video)\n"
            "   👎 — o‘tkazib yuborish\n"
            "   ↩️ — oldingi anketaga qaytish (VIP)\n"
            "   ⚠️ — shikoyat yuborish\n"
            "   🏠 — asosiy menyuga qaytish\n\n"
            "👑 <b>2. VIP status</b>\n"
            "└ Cheksiz imkoniyatlar va tariflar:\n"
            "   • Kunlik cheksiz ko‘rishlar\n"
            "   • «Kim menga layk bosdi» bo‘limiga kirish\n"
            "   • Barcha 6 davlat bo‘ylab qidiruv\n"
            "   • Ovozli va dumaloq video xabarlar 💌\n"
            "   • Lentada yuqori o‘rin va 👑 / 💎 belgisi\n"
            "   • Bepul VIP: <b>10 do‘st = 7 kun VIP</b>\n"
            "   • Telegram Stars qaytarish 48 soat ichida\n\n"
            "❤️ <b>3. Kim menga layk bosdi</b>\n"
            "└ Sizga layk bosganlar ro‘yxatini Mini App orqali ochadi (VIP).\n\n"
            "👤 <b>4. Mening anketam</b>\n"
            "└ Profilingizni ko‘rish va tahrirlash:\n"
            "   📸 <b>Rasm</b> — asosiy rasmni almashtirish\n"
            "   📝 <b>O‘zim / Qiziqishlar</b> — matnni yangilash (400 belgigacha)\n"
            "   📍 <b>Mamlakat va shahar</b> — mamlakat va shaharni qo‘lda kiritish\n"
            "   ⏸ <b>Pauza / Faol</b> — anketani vaqtincha yashirish yoki yoqish\n"
            "   🌍 <b>Qidiruv davlati</b> — mamlakat tanlash (VIP)\n\n"
            "📖 <b>5. Yordam</b>\n"
            "└ Barcha tugmalar va qoidalar bo‘yicha to‘liq yo‘riqnoma.\n\n"
            "🌐 <b>Язык / Til</b>\n"
            "└ Interfeys va avtotarjima tilini tanlash (RU, UZ, KZ, KG, TM, AZ).\n\n"
            "<b>🛡 Xavfsizlik:</b>\n"
            "• <b>12–17</b> va <b>18–35</b> yosh toifalari alohida ajratilgan.\n"
            "• Jonli video-tekshiruv <b>☑️</b> belgisini beradi."
        ),
        "banned_msg": "🚫 Akkauntingiz bloklangan.\nMuddat: <b>{until}</b>\nSabab: {reason}",
        "perm_banned": "umrbod",
        "nudge_msg": "👋 Anketalarni ko‘rish uchun tanishuv lentasiga kiring.",
    },
    "kz": {
        "welcome_new": "✨ <b>Қош келдіңіз!</b>\nСізді осында көргенімізге қуаныштымыз — танысып, жаңа достар табайық.\n\n🌐 Тілді таңдаңыз:",
        "welcome_back": "👋 Қайта оралуыңызбен, <b>{name}</b>!\nМәзірден әрекетті таңдаңыз:",
        "choose_lang": "🌐 Тілді таңдаңыз:",
        "rules_text": "📜 <b>Қауымдастық ережелері:</b>\nТыйым салынады: 18+/NSFW, спам, алаяқтық, бөтен фото, жалған жыныс немесе жас (12–35 жас).\nЕрежені қабылдау үшін батырманы басыңыз.",
        "btn_accept_rules": "✅ Ережелерді қабылдаймын",
        "btn_cancel": "❌ Бас тарту",
        "btn_skip": "⏭ Өткізіп жіберу",
        "btn_back": "⬅️ Артқа",
        "btn_im_human": "✅ Мен адаммын",
        "anti_raid_prompt": "🛡 Спамнан қорғау қосылды. «✅ Мен адаммын» батырмасын басыңыз.",
        "ask_name": "✏️ Есіміңіз кім? (2–30 таңба):",
        "ask_age": "🎂 Жасыңызды жазыңыз (12–35):",
        "bad_age": "⚠️ Жас 12 мен 35 аралығында болуы керек.",
        "ask_gender": "👤 Жынысыңызды таңдаңыз:",
        "btn_male": "👨 Жігіт",
        "btn_female": "👩 Қыз",
        "ask_target_gender": "🔍 Кімді іздейсіз?",
        "btn_target_male": "👨 Жігіттер",
        "btn_target_female": "👩 Қыздар",
        "btn_target_all": "👥 Барлығы",
        "ask_photo": "📸 Бетіңіз анық көрінетін 1 фото жіберіңіз:",
        "photo_duplicate": "⚠️ Бұл фото басқа аккаунтта бар. Жаңа фото жіберіңіз.",
        "ask_verify_video": "🎥 Жыныс пен жасты растау үшін камерадан <b>дөңгелек видео (video_note)</b> түсіріп жіберіңіз (3–5 сек).\n⚠️ Басқа жерден жіберілген видео қабылданбайды.",
        "bad_verify_video": "⚠️ Камерадан тікелей түсірілген дөңгелек видео керек.",
        "verify_queued": "⏳ Видео тексеруге жіберілді! Анкетаны аяқтаңыз.",
        "ask_bio": "📝 Өзіңіз және қызығушылықтарыңыз туралы жазыңыз (400 таңбаға дейін, немесе «⏭ Өткізіп жіберу»):",
        "bio_too_long": "⚠️ Ең көбі 400 таңба (қазір {count}). Мәтінді қысқартып қайта жіберіңіз:",
        "btn_send_geo": "📍 Геолокацияны жіберу",
        "ask_geo": "📍 Геолокацияны жіберу үшін телефоныңызда орналасқан жерді қосып, төмендегі батырманы басыңыз.\nНемесе <b>еліңіз бен қалаңызды</b> үтір арқылы жазыңыз (мысалы: <code>Қазақстан, Алматы</code>):",
        "geo_bad_format": "⚠️ Ел мен қаланы үтір арқылы жазыңыз (мысалы: <code>Қазақстан, Алматы</code>):",
        "geo_updated": "✅ Орналасқан жер сақталды: <b>{loc}</b>",
        "geo_saved": "✅ Геолокация сақталды және анкеталарды таңдауда пайдаланылады.",
        "geo_name_prompt": "📍 Координаттар сақталды. Анкетада ел мен қаланы көрсету үшін оларды үтір арқылы жазыңыз. Координаттар ботта қалады және сыртқы қызметтерге жіберілмейді. Немесе «⏭ Өткізіп жіберу» батырмасын басыңыз.",
        "geo_location": "геолокация бойынша",
        "username_missing": "⚠️ Танысу үшін Telegram-да <b>@username</b> болуы керек.",
        "btn_check_username": "🔄 Username тексеру",
        "reg_done": "🎉 Анкета дайын! Танысу лентасына қош келдіңіз.",
        "main_menu_title": "🏠 Басты мәзір:",
        "btn_m1": "🔥 1. Анкеталарды көру",
        "btn_m4": "👑 2. VIP статус",
        "btn_m3": "❤️ 3. Маған кім лайк басты",
        "btn_m2": "👤 4. Менің анкетам",
        "btn_m5": "📖 5. Көмек",
        "btn_lang": "🌐 Язык / Til",
        "btn_admin": "👑 Админ-панель",
        "btn_mod": "🛡 Модератор панелі",
        "btn_like": "❤️",
        "btn_superlike": "💌",
        "btn_dislike": "👎",
        "btn_rewind": "↩️",
        "btn_report": "⚠️",
        "btn_stop_feed": "🏠 Мәзір",
        "ice1": "🎵 Сүйікті әнің қандай?",
        "ice2": "☕️ Серуендеу ме, әлде кофехана ма?",
        "ice3": "✨ Менің вайбымды 1-ден 10-ға дейін бағала",
        "ice4": "🎬 Жақсы фильм ұсын",
        "superlike_prompt": "💌 Дайын сұрақты таңдаңыз немесе хабар жазыңыз (VIP дауыс, аудио не видео жібере алады):",
        "bad_superlike_media": "⚠️ Мәтін, дауыс, аудио немесе дөңгелек видео жіберіңіз.",
        "superlike_sent": "💌 Хабар жіберілді!",
        "feed_empty": "😔 Анкеталар уақытша бітті.",
        "daily_limit_reached": "⏳ Күндік лимит бітті. 👑 VIP алыңыз!",
        "online_now": "🟢 Желіде",
        "online_today": "🟡 Бүгін болды",
        "online_recent": "⚪ Жақында болды",
        "match_msg": "🎉 <b>Өзара симпатия!</b>\n<b>{name}, {age}</b> сізді де ұнатты!",
        "btn_write_dm": "💬 Жазу",
        "new_like_notify": "❤️ Біреу анкетаңызға лайк басты! 3 сағат ішінде лентадан көрмесеңіз, лайк «3. Маған кім лайк басты» (VIP) бөлімінде шығады.",
        "new_superlike_notify": "💌 Сізге хабар келді!",
        "report_prompt": "⚠️ Шағым себебін жазыңыз:",
        "report_sent": "✅ Шағым жіберілді.",
        "profile_paused": "⏸ Анкета үзілісте.",
        "profile_resumed": "▶️ Анкета белсенді!",
        "btn_edit_name": "✏️ Есім",
        "btn_edit_photo": "📸 Фото",
        "btn_edit_bio": "📝 Өзім / Қызығушылықтар",
        "btn_edit_geo": "📍 Ел және қала",
        "btn_edit_target_gender": "🔍 Кімді іздеу",
        "btn_edit_gender": "👤 Жыныс",
        "btn_toggle_pause": "⏸ Үзіліс / Белсенді",
        "btn_vip_country": "🌍 Елді таңдау (VIP)",
        "vip_only": "👑 Тек VIP қолданушыларға!",
        "likes_open_webapp": "📱 Mini App ашыңыз:",
        "btn_open_webapp": "📱 Маған кім лайк басты",
        "vip_menu_title": "👑 <b>VIP статус</b>\n• Қызығушылықтар бойынша іздеу\n• Mini App «Маған кім лайк басты»\n• Дауыс пен видео 💌\n• Топ-лента, 6 ел, шексіз көру\n\nБелгі: 👑 / 💎\nСтатус: <b>{status}</b>",
        "btn_vip_ref": "🎁 Сынақ (Достар үшін)",
        "btn_vip_w": "⭐ 1 апта — 60 жұлдыз",
        "btn_vip_m": "⭐ 1 ай — 120 жұлдыз",
        "btn_vip_q": "⭐ 3 ай — 280 жұлдыз",
        "btn_vip_y": "⭐ 1 жыл — 450 жұлдыз",
        "btn_vip_f": "💎 Мәңгі — 1000 жұлдыз",
        "btn_vip_refunds": "↩️ Жұлдызды қайтару",
        "ref_info": "🎁 <b>10 дос = 7 күн VIP!</b>\n<code>{link}</code>\nСаны: <b>{count}</b>",
        "ref_reward": "🎉 {count} дос үшін +{days} күн VIP!",
        "vip_granted": "🎉 VIP іске қосылды!",
        "refund_empty": "Сатып алулар жоқ.",
        "refund_not_eligible": "Бұл төлем өңделген немесе қайтару мерзімі аяқталған.",
        "refund_btn": "💸 Қайтаруды сұрау",
        "refund_requested": "⏳ Сұрау жіберілді. Админге жазыңыз:",
        "btn_contact_admin": "👑 Админге жазу",
        "help_text": (
            "📖 <b>Бот бойынша толық нұсқаулық</b>\n\n"
            "🔥 <b>1. Анкеталарды көру</b> — ❤️ лайк, 💌 супер-лайк, 👎 өткізіп жіберу, ↩️ артқа (VIP), ⚠️ шағым.\n"
            "👑 <b>2. VIP статус</b> — шексіз көру, 6 ел, Mini App, 10 дос = 7 күн VIP.\n"
            "❤️ <b>3. Маған кім лайк басты</b> — Mini App тізімі (VIP).\n"
            "👤 <b>4. Менің анкетам</b> — фото, өзім туралы (400 таңба), ел және қала, үзіліс.\n"
            "📖 <b>5. Көмек</b> — барлық батырмалар мен ережелер.\n"
            "🌐 <b>Язык / Til</b> — тілді ауыстыру."
        ),
        "banned_msg": "🚫 Аккаунт бұғатталған.\nМерзімі: <b>{until}</b>\nСебебі: {reason}",
        "perm_banned": "мәңгі",
        "nudge_msg": "👋 Анкеталарды көру үшін танысу лентасына кіріңіз.",
    },
    "kg": {
        "welcome_new": "✨ <b>Кош келиңиз!</b>\nСизди бул жерде көргөнүбүзгө кубанычтабыз — келиңиз таанышып, жаңы досторду табабыз.\n\n🌐 Тилди тандаңыз:",
        "welcome_back": "👋 Кайра келишиңиз менен, <b>{name}</b>!\nМенюдан аракетти тандаңыз:",
        "choose_lang": "🌐 Тилди тандаңыз:",
        "rules_text": "📜 <b>Коомчулук эрежелери:</b>\nТыюу салынат: 18+/NSFW, спам, алдамчылык, бөтөн сүрөт, жалган жыныс же жаш (12–35 жаш).",
        "btn_accept_rules": "✅ Эрежелерди кабыл алам",
        "btn_cancel": "❌ Жокко чыгаруу",
        "btn_skip": "⏭ Өткөрүп жиберүү",
        "btn_back": "⬅️ Артка",
        "btn_im_human": "✅ Мен адаммын",
        "anti_raid_prompt": "🛡 Спамдан коргоо. «✅ Мен адаммын» баскычын басыңыз.",
        "ask_name": "✏️ Атыңыз ким? (2–30 белги):",
        "ask_age": "🎂 Жашыңызды жазыңыз (12–35):",
        "bad_age": "⚠️ Жаш 12–35 аралыгында болушу керек.",
        "ask_gender": "👤 Жынысыңыз:",
        "btn_male": "👨 Бала",
        "btn_female": "👩 Кыз",
        "ask_target_gender": "🔍 Кимди издейсиз?",
        "btn_target_male": "👨 Балдар",
        "btn_target_female": "👩 Кыздар",
        "btn_target_all": "👥 Баары",
        "ask_photo": "📸 Жүзүңүз даана көрүнгөн 1 сүрөт жөнөтүңүз:",
        "photo_duplicate": "⚠️ Бул сүрөт башка аккаунтта бар. Жаңы сүрөт жөнөтүңүз.",
        "ask_verify_video": "🎥 Камерадан <b>тегерек видео (video_note)</b> тартып жөнөтүңүз (3–5 сек).\n⚠️ Жөнөтүлгөн видео кабыл алынбайт.",
        "bad_verify_video": "⚠️ Камерадан тирүү тегерек видео керек.",
        "verify_queued": "⏳ Видео текшерүүгө жөнөтүлдү! Анкетаны бүтүрүңүз.",
        "ask_bio": "📝 Өзүңүз жана кызыгууларыңыз жөнүндө жазыңыз (400 белгиге чейин, же «⏭ Өткөрүп жиберүү»):",
        "bio_too_long": "⚠️ Эң көп 400 белги (азыр {count}). Кыскартып кайра жөнөтүңүз:",
        "btn_send_geo": "📍 Геолокацияны жөнөтүү",
        "ask_geo": "📍 Геолокацияны жөнөтүү үчүн телефонуңузда жайгашкан жерди күйгүзүп, төмөндөгү баскычты басыңыз.\nЖе <b>өлкөңүздү жана шаарыңызды</b> үтүр аркылуу жазыңыз (мисалы: <code>Кыргызстан, Бишкек</code>):",
        "geo_bad_format": "⚠️ Өлкө менен шаарды үтүр аркылуу жазыңыз (мисалы: <code>Кыргызстан, Бишкек</code>):",
        "geo_updated": "✅ Дарек сакталды: <b>{loc}</b>",
        "geo_saved": "✅ Геолокация сакталды жана анкеталарды тандоодо колдонулат.",
        "geo_name_prompt": "📍 Координаттар сакталды. Анкетада өлкө менен шаарды көрсөтүү үчүн аларды үтүр аркылуу жазыңыз. Координаттар ботто калат жана тышкы кызматтарга жөнөтүлбөйт. Же «⏭ Өткөрүп жиберүү» баскычын басыңыз.",
        "geo_location": "геолокация боюнча",
        "username_missing": "⚠️ Таанышуу үчүн Telegram'да <b>@username</b> керек.",
        "btn_check_username": "🔄 Username текшерүү",
        "reg_done": "🎉 Анкета даяр!",
        "main_menu_title": "🏠 Башкы меню:",
        "btn_m1": "🔥 1. Анкеталарды көрүү",
        "btn_m4": "👑 2. VIP статус",
        "btn_m3": "❤️ 3. Ким мага лайк басты",
        "btn_m2": "👤 4. Менин анкетам",
        "btn_m5": "📖 5. Жардам",
        "btn_lang": "🌐 Язык / Til",
        "btn_admin": "👑 Админ-панель",
        "btn_mod": "🛡 Модератор панели",
        "btn_like": "❤️",
        "btn_superlike": "💌",
        "btn_dislike": "👎",
        "btn_rewind": "↩️",
        "btn_report": "⚠️",
        "btn_stop_feed": "🏠 Меню",
        "ice1": "🎵 Сүйүктүү ырың кайсы?",
        "ice2": "☕️ Сейилдөөбү же кофеби?",
        "ice3": "✨ Вайбымды 1–10 баала",
        "ice4": "🎬 Жакшы кино сунушта",
        "superlike_prompt": "💌 Суроо тандаңыз же жазыңыз (VIP үн, аудио же тегерек видео жөнөтө алат):",
        "bad_superlike_media": "⚠️ Текст, үн, аудио же тегерек видео жөнөтүңүз.",
        "superlike_sent": "💌 Жөнөтүлдү!",
        "feed_empty": "😔 Анкеталар убактылуу түгөндү.",
        "daily_limit_reached": "⏳ Күндүк лимит бүттү. 👑 VIP алыңыз!",
        "online_now": "🟢 Онлайн",
        "online_today": "🟡 Бүгүн кирген",
        "online_recent": "⚪ Жакында кирген",
        "match_msg": "🎉 <b>Өз ара симпатия!</b>\n<b>{name}, {age}</b> менен дал келдиңиз!",
        "btn_write_dm": "💬 Жазуу",
        "new_like_notify": "❤️ Анкетаңызга лайк басышты! 3 саат ичинде лентадан көрбөсөңүз, лайк «3. Ким мага лайк басты» (VIP) бөлүмүндө чыгат.",
        "new_superlike_notify": "💌 Сизге билдирүү келди!",
        "report_prompt": "⚠️ Даттануу себеби:",
        "report_sent": "✅ Даттануу жөнөтүлдү.",
        "profile_paused": "⏸ Анкета тыныгууда.",
        "profile_resumed": "▶️ Анкета активдүү!",
        "btn_edit_name": "✏️ Аты",
        "btn_edit_photo": "📸 Сүрөт",
        "btn_edit_bio": "📝 Өзүм / Кызыгуулар",
        "btn_edit_geo": "📍 Өлкө жана шаар",
        "btn_edit_target_gender": "🔍 Кимди издөө",
        "btn_edit_gender": "👤 Жыныс",
        "btn_toggle_pause": "⏸ Тыныгуу / Активдүү",
        "btn_vip_country": "🌍 Өлкө тандоо (VIP)",
        "vip_only": "👑 VIP колдонуучулар үчүн гана!",
        "likes_open_webapp": "📱 Mini App ачыңыз:",
        "btn_open_webapp": "📱 Ким мага лайк басты",
        "vip_menu_title": "👑 <b>VIP статус</b>\n• Кызыгуулар боюнча издөө\n• Mini App\n• Үн/видео 💌\n• 6 өлкө, чексиз көрүү\n\nБелги: 👑 / 💎\nСтатус: <b>{status}</b>",
        "btn_vip_ref": "🎁 Сыноо (Достор үчүн)",
        "btn_vip_w": "⭐ 1 жума — 60 жылдыз",
        "btn_vip_m": "⭐ 1 ай — 120 жылдыз",
        "btn_vip_q": "⭐ 3 ай — 280 жылдыз",
        "btn_vip_y": "⭐ 1 жыл — 450 жылдыз",
        "btn_vip_f": "💎 Түбөлүк — 1000 жылдыз",
        "btn_vip_refunds": "↩️ Жылдызды кайтаруу",
        "ref_info": "🎁 <b>10 дос = 7 күн VIP!</b>\n<code>{link}</code>\nСаны: <b>{count}</b>",
        "ref_reward": "🎉 {count} дос үчүн +{days} күн VIP!",
        "vip_granted": "🎉 VIP активдештирилди!",
        "refund_empty": "Сатып алуулар жок.",
        "refund_not_eligible": "Бул төлөм иштетилген же кайтаруу мөөнөтү бүткөн.",
        "refund_btn": "💸 Кайтарууну суроо",
        "refund_requested": "⏳ Суроо жөнөтүлдү. Админге жазыңыз:",
        "btn_contact_admin": "👑 Админге жазуу",
        "help_text": (
            "📖 <b>Бот боюнша толук жардам</b>\n\n"
            "🔥 <b>1. Анкеталарды көрүү</b> — ❤️ лайк, 💌 супер-лайк, 👎 өткөрүү, ↩️ артка (VIP), ⚠️ даттануу.\n"
            "👑 <b>2. VIP статус</b> — чексиз көрүү, 6 өлкө, Mini App, 10 дос = 7 күн VIP.\n"
            "❤️ <b>3. Ким мага лайк басты</b> — Mini App тизмеси (VIP).\n"
            "👤 <b>4. Менин анкетам</b> — сүрөт, өзүм жөнүндө (400 белги), өлкө жана шаар, тыныгуу.\n"
            "📖 <b>5. Жардам</b> — бардык баскычтар боюнча нускама.\n"
            "🌐 <b>Язык / Til</b> — тилди өзгөртүү."
        ),
        "banned_msg": "🚫 Аккаунт бөгөттөлдү.\nМөөнөтү: <b>{until}</b>\nСебеби: {reason}",
        "perm_banned": "түбөлүк",
        "nudge_msg": "👋 Анкеталарды көрүү үчүн таанышуу лентасына кириңиз.",
    },
    "tm": {
        "welcome_new": "✨ <b>Hoş geldiňiz!</b>\nSizi şu ýerde görenimize şat — geliň tanyşalyň we täze dostlar tapalyň.\n\n🌐 Dil saýlaň:",
        "welcome_back": "👋 Gaýdyp geleniňiz bilen, <b>{name}</b>!\nMenýudan saýlaň:",
        "choose_lang": "🌐 Dil saýlaň:",
        "rules_text": "📜 <b>Düzgünler:</b>\nGadagan: 18+/NSFW, spam, aldawçylyk, ýalan surat, ýalan jyns ýa-da ýaş (12–35 ýaş).",
        "btn_accept_rules": "✅ Düzgünleri kabul edýärin",
        "btn_cancel": "❌ Ýatyr",
        "btn_skip": "⏭ Geçir",
        "btn_back": "⬅️ Yza",
        "btn_im_human": "✅ Men adam",
        "anti_raid_prompt": "🛡 Spamdan gorag. «✅ Men adam» basyň.",
        "ask_name": "✏️ Adyňyz näme? (2–30 harp):",
        "ask_age": "🎂 Ýaşyňyzy ýazyň (12–35):",
        "bad_age": "⚠️ Ýaş 12–35 aralygynda bolmaly.",
        "ask_gender": "👤 Jynsyňyz:",
        "btn_male": "👨 Oglan",
        "btn_female": "👩 Gyz",
        "ask_target_gender": "🔍 Kimi gözleýärsiňiz?",
        "btn_target_male": "👨 Oglanlar",
        "btn_target_female": "👩 Gyzlar",
        "btn_target_all": "👥 Hemmeler",
        "ask_photo": "📸 Ýüzüňiz aýdyň görünýän 1 surat iberiň:",
        "photo_duplicate": "⚠️ Bu surat başga hasapda bar. Täze surat iberiň.",
        "ask_verify_video": "🎥 Kameradan <b>tegelek wideo (video_note)</b> ýazyp iberiň (3–5 sek).\n⚠️ Iberilen wideo kabul edilmeýär.",
        "bad_verify_video": "⚠️ Kameradan janly tegelek wideo gerek.",
        "verify_queued": "⏳ Wideo barlaga iberildi! Anketany tamamlaň.",
        "ask_bio": "📝 Özüňiz we gyzyklanmalaryňyz hakda ýazyň (400 harpa çenli, ýa-da «⏭ Geçir»):",
        "bio_too_long": "⚠️ Iň köp 400 harp (häzir {count}). Gysgaldyp täzeden iberiň:",
        "btn_send_geo": "📍 Geolokasiýany ugratmak",
        "ask_geo": "📍 Geolokasiýany ibermek üçin telefonda ýerleşýän ýeri açyň we aşakdaky düwmä basyň.\nÝa-da <b>ýurduňyzy we şäheriňizi</b> otur bilen ýazyň (mysal: <code>Türkmenistan, Aşgabat</code>):",
        "geo_bad_format": "⚠️ Ýurt we şäheri otur bilen ýazyň (mysal: <code>Türkmenistan, Aşgabat</code>):",
        "geo_updated": "✅ Ýerleşýän ýeriňiz ýatda saklandy: <b>{loc}</b>",
        "geo_saved": "✅ Geolokasiýa saklandy we anketalary saýlamakda ulanylar.",
        "geo_name_prompt": "📍 Koordinatlar saklandy. Anketada ýurt we şäheri görkezmek üçin olary otur bilen ýazyň. Koordinatlar botda galar we daşarky hyzmatlara iberilmez. Ýa-da «⏭ Geçir» düwmesine basyň.",
        "geo_location": "geolokasiýa boýunça",
        "username_missing": "⚠️ Tanyşmak üçin Telegram-da <b>@username</b> gerek.",
        "btn_check_username": "🔄 Username barla",
        "reg_done": "🎉 Anketa taýýar!",
        "main_menu_title": "🏠 Esasy menýu:",
        "btn_m1": "🔥 1. Anketalary gör",
        "btn_m4": "👑 2. VIP status",
        "btn_m3": "❤️ 3. Kim maňa laýk basdy",
        "btn_m2": "👤 4. Meniň anketam",
        "btn_m5": "📖 5. Kömek",
        "btn_lang": "🌐 Язык / Til",
        "btn_admin": "👑 Admin-panel",
        "btn_mod": "🛡 Moderator paneli",
        "btn_like": "❤️",
        "btn_superlike": "💌",
        "btn_dislike": "👎",
        "btn_rewind": "↩️",
        "btn_report": "⚠️",
        "btn_stop_feed": "🏠 Menýu",
        "ice1": "🎵 Halaýan aýdymyň haýsy?",
        "ice2": "☕️ Gezelençmi ýa kofemi?",
        "ice3": "✨ Waýbymy 1–10 bahala",
        "ice4": "🎬 Gowy kino maslahat ber",
        "superlike_prompt": "💌 Sorag saýlaň ýa-da hat ýazyň (VIP ses, audio ýa-da tegelek wideo iberip biler):",
        "bad_superlike_media": "⚠️ Tekst, ses, audio ýa-da tegelek wideo iberiň.",
        "superlike_sent": "💌 Iberildi!",
        "feed_empty": "😔 Anketalar gutardy.",
        "daily_limit_reached": "⏳ Gündelik çäk gutardy. 👑 VIP alyň!",
        "online_now": "🟢 Onlaýn",
        "online_today": "🟡 Şu gün girdi",
        "online_recent": "⚪ Ýakynda girdi",
        "match_msg": "🎉 <b>Özara laýk!</b>\n<b>{name}, {age}</b> bilen tanyşyň!",
        "btn_write_dm": "💬 Ýaz",
        "new_like_notify": "❤️ Anketiňize laýk basdylar! 3 sagadyň içinde lentada görmeseňiz, laýk «3. Kim maňa laýk basdy» (VIP) bölüminde görner.",
        "new_superlike_notify": "💌 Size hat geldi!",
        "report_prompt": "⚠️ Şikaýat sebäbi:",
        "report_sent": "✅ Şikaýat iberildi.",
        "profile_paused": "⏸ Anketa arakesmede.",
        "profile_resumed": "▶️ Anketa işjeň!",
        "btn_edit_name": "✏️ Ady",
        "btn_edit_photo": "📸 Surat",
        "btn_edit_bio": "📝 Özüm / Gyzyklanmalar",
        "btn_edit_geo": "📍 Ýurt we şäher",
        "btn_edit_target_gender": "🔍 Kimi gözlemek",
        "btn_edit_gender": "👤 Jyns",
        "btn_toggle_pause": "⏸ Arakesme / Işjeň",
        "btn_vip_country": "🌍 Ýurt saýla (VIP)",
        "vip_only": "👑 Diňe VIP üçin!",
        "likes_open_webapp": "📱 Mini App açyň:",
        "btn_open_webapp": "📱 Kim maňa laýk basdy",
        "vip_menu_title": "👑 <b>VIP status</b>\n• Gyzyklanma boýunça gözleg\n• Mini App\n• Ses/wideo 💌\n• 6 ýurt, çäksiz görüş\n\nNyşan: 👑 / 💎\nStatus: <b>{status}</b>",
        "btn_vip_ref": "🎁 Synag (Dostlar üçin)",
        "btn_vip_w": "⭐ 1 hepde — 60 ýyldyz",
        "btn_vip_m": "⭐ 1 aý — 120 ýyldyz",
        "btn_vip_q": "⭐ 3 aý — 280 ýyldyz",
        "btn_vip_y": "⭐ 1 ýyl — 450 ýyldyz",
        "btn_vip_f": "💎 Hemişelik — 1000 ýyldyz",
        "btn_vip_refunds": "↩️ Ýyldyz yzyna al",
        "ref_info": "🎁 <b>10 dost = 7 gün VIP!</b>\n<code>{link}</code>\nSan: <b>{count}</b>",
        "ref_reward": "🎉 {count} dost üçin +{days} gün VIP!",
        "vip_granted": "🎉 VIP işjeňleşdi!",
        "refund_empty": "Satyn alma ýok.",
        "refund_not_eligible": "Bu töleg eýýäm işlenildi ýa-da yzyna gaýtarmak möhleti geçdi.",
        "refund_btn": "💸 Yzyna sora",
        "refund_requested": "⏳ Talap iberildi. Admine ýazyň:",
        "btn_contact_admin": "👑 Admine ýaz",
        "help_text": (
            "📖 <b>Bot boýunça doly gollanma</b>\n\n"
            "🔥 <b>1. Anketalary gör</b> — ❤️ laýk, 💌 super-laýk, 👎 geçir, ↩️ yza (VIP), ⚠️ şikaýat.\n"
            "👑 <b>2. VIP status</b> — çäksiz görüş, 6 ýurt, Mini App, 10 dost = 7 gün VIP.\n"
            "❤️ <b>3. Kim maňa laýk basdy</b> — Mini App sanawy (VIP).\n"
            "👤 <b>4. Meniň anketam</b> — surat, özüm hakda (400 harp), ýurt we şäher, arakesme.\n"
            "📖 <b>5. Kömek</b> — ähli düwmeler boýunça düşündiriş.\n"
            "🌐 <b>Язык / Til</b> — dil saýlamak."
        ),
        "banned_msg": "🚫 Hasap bloklandy.\nMöhleti: <b>{until}</b>\nSebäbi: {reason}",
        "perm_banned": "hemişelik",
        "nudge_msg": "👋 Anketalara seretmek üçin tanyşlyk lentasyna giriň.",
    },
    "az": {
        "welcome_new": "✨ <b>Xoş gəldiniz!</b>\nSizi burada görməyimizə şadıq — gəlin tanış olaq və yeni dostlar tapaq.\n\n🌐 Dil seçin:",
        "welcome_back": "👋 Yenidən xoş gəldin, <b>{name}</b>!\nMenyudan seçim et:",
        "choose_lang": "🌐 Dil seçin:",
        "rules_text": "📜 <b>İcma qaydaları:</b>\nQadağandır: 18+/NSFW, spam, dələduzluq, yad şəkil, saxta cins və ya yaş (12–35 yaş).",
        "btn_accept_rules": "✅ Qaydaları qəbul edirəm",
        "btn_cancel": "❌ Ləğv et",
        "btn_skip": "⏭ Keç",
        "btn_back": "⬅️ Geri",
        "btn_im_human": "✅ Mən insanam",
        "anti_raid_prompt": "🛡 Spam qoruması. «✅ Mən insanam» düyməsinə toxunun.",
        "ask_name": "✏️ Adınız nədir? (2–30 simvol):",
        "ask_age": "🎂 Yaşınızı yazın (12–35):",
        "bad_age": "⚠️ Yaş 12–35 arası olmalıdır.",
        "ask_gender": "👤 Cinsiniz:",
        "btn_male": "👨 Oğlan",
        "btn_female": "👩 Qız",
        "ask_target_gender": "🔍 Kimi axtarırsınız?",
        "btn_target_male": "👨 Oğlanlar",
        "btn_target_female": "👩 Qızlar",
        "btn_target_all": "👥 Hamı",
        "ask_photo": "📸 Üzünüz aydın görünən 1 şəkil göndərin:",
        "photo_duplicate": "⚠️ Bu şəkil başqa hesabda istifadə olunub. Yeni şəkil göndərin.",
        "ask_verify_video": "🎥 Kameradan <b>yumru video (video_note)</b> çəkib göndərin (3–5 san).\n⚠️ Yönləndirilmiş video qəbul edilmir.",
        "bad_verify_video": "⚠️ Kameradan canlı yumru video lazımdır.",
        "verify_queued": "⏳ Video yoxlanışa göndərildi! Anketi tamamlayın.",
        "ask_bio": "📝 Özünüz və maraqlarınız haqqında yazın (400 simvola qədər, və ya «⏭ Keç»):",
        "bio_too_long": "⚠️ Maksimum 400 simvol (hazırda {count}). Mətni qısaldıb yenidən göndərin:",
        "btn_send_geo": "📍 Geolokasiya göndər",
        "ask_geo": "📍 Geolokasiyanı göndərmək üçün telefonda məkanı aktiv edin və aşağıdakı düyməyə basın.\nVə ya <b>ölkənizi və şəhərinizi</b> vergüllə yazın (məsələn: <code>Azərbaycan, Bakı</code>):",
        "geo_bad_format": "⚠️ Ölkə və şəhəri vergüllə yazın (məsələn: <code>Azərbaycan, Bakı</code>):",
        "geo_updated": "✅ Məkan yadda saxlanıldı: <b>{loc}</b>",
        "geo_saved": "✅ Geolokasiya yadda saxlanıldı və anketaların seçilməsində istifadə olunacaq.",
        "geo_name_prompt": "📍 Koordinatlar saxlanıldı. Anketdə ölkə və şəhəri göstərmək üçün onları vergüllə yazın. Koordinatlar botda qalacaq və xarici xidmətlərə göndərilməyəcək. Və ya «⏭ Keç» düyməsinə basın.",
        "geo_location": "geolokasiyaya görə",
        "username_missing": "⚠️ Tanışlıq üçün Telegram-da <b>@username</b> olmalıdır.",
        "btn_check_username": "🔄 Username yoxla",
        "reg_done": "🎉 Anket hazırdır!",
        "main_menu_title": "🏠 Əsas menyu:",
        "btn_m1": "🔥 1. Anketlərə bax",
        "btn_m4": "👑 2. VIP status",
        "btn_m3": "❤️ 3. Mənə kim layk atdı",
        "btn_m2": "👤 4. Mənim anketim",
        "btn_m5": "📖 5. Kömək",
        "btn_lang": "🌐 Язык / Til",
        "btn_admin": "👑 Admin paneli",
        "btn_mod": "🛡 Moderator paneli",
        "btn_like": "❤️",
        "btn_superlike": "💌",
        "btn_dislike": "👎",
        "btn_rewind": "↩️",
        "btn_report": "⚠️",
        "btn_stop_feed": "🏠 Menyu",
        "ice1": "🎵 Sevimli mahnın hansıdır?",
        "ice2": "☕️ Gəzinti yoxsa kofe?",
        "ice3": "✨ Vaybımı 1–10 qiymətləndir",
        "ice4": "🎬 Yaxşı film tövsiyə et",
        "superlike_prompt": "💌 Hazır sual seçin və ya mesaj yazın (VIP səs, audio və ya yumru video göndərə bilər):",
        "bad_superlike_media": "⚠️ Mətn, səs, audio və ya yumru video göndərin.",
        "superlike_sent": "💌 Göndərildi!",
        "feed_empty": "😔 Anketlər bitdi.",
        "daily_limit_reached": "⏳ Gündəlik limit bitdi. 👑 VIP alın!",
        "online_now": "🟢 Onlayn",
        "online_today": "🟡 Bu gün olub",
        "online_recent": "⚪ Bu yaxınlarda olub",
        "match_msg": "🎉 <b>Qarşılıqlı simpatiya!</b>\n<b>{name}, {age}</b> ilə uyğun gəldiniz!",
        "btn_write_dm": "💬 Mesaj yaz",
        "new_like_notify": "❤️ Anketinizi bəyəndilər! 3 saat ərzində lentada görməsəniz, bəyənmə «3. Mənə kim layk atdı» (VIP) bölməsində görünəcək.",
        "new_superlike_notify": "💌 Sizə mesaj gəldi!",
        "report_prompt": "⚠️ Şikayət səbəbi:",
        "report_sent": "✅ Şikayət göndərildi.",
        "profile_paused": "⏸ Anket fasilədədir.",
        "profile_resumed": "▶️ Anket aktivdir!",
        "btn_edit_name": "✏️ Ad",
        "btn_edit_photo": "📸 Şəkil",
        "btn_edit_bio": "📝 Haqqımda / Maraqlar",
        "btn_edit_geo": "📍 Ölkə və şəhər",
        "btn_edit_target_gender": "🔍 Kimi axtarmaq",
        "btn_edit_gender": "👤 Cins",
        "btn_toggle_pause": "⏸ Fasilə / Aktiv",
        "btn_vip_country": "🌍 Ölkə seçimi (VIP)",
        "vip_only": "👑 Yalnız VIP üçün!",
        "likes_open_webapp": "📱 Mini App açın:",
        "btn_open_webapp": "📱 Mənə kim layk atdı",
        "vip_menu_title": "👑 <b>VIP status</b>\n• Maraqlara görə axtarış\n• Mini App\n• Səs/video 💌\n• 6 ölkə, limitsiz baxış\n\nNişan: 👑 / 💎\nStatus: <b>{status}</b>",
        "btn_vip_ref": "🎁 Sınaq (Dostlar üçün)",
        "btn_vip_w": "⭐ 1 həftə — 60 ulduz",
        "btn_vip_m": "⭐ 1 ay — 120 ulduz",
        "btn_vip_q": "⭐ 3 ay — 280 ulduz",
        "btn_vip_y": "⭐ 1 il — 450 ulduz",
        "btn_vip_f": "💎 Ömürlük — 1000 ulduz",
        "btn_vip_refunds": "↩️ Ulduz geri qaytarma",
        "ref_info": "🎁 <b>10 dost = 7 gün VIP!</b>\n<code>{link}</code>\nSay: <b>{count}</b>",
        "ref_reward": "🎉 {count} dost üçün +{days} gün VIP!",
        "vip_granted": "🎉 VIP aktivləşdirildi!",
        "refund_empty": "Alış yoxdur.",
        "refund_not_eligible": "Bu ödəniş artıq işlənib və ya geri qaytarma müddəti bitib.",
        "refund_btn": "💸 Geri qaytarma istə",
        "refund_requested": "⏳ Sorğu göndərildi. Adminə yazın:",
        "btn_contact_admin": "👑 Adminə yaz",
        "help_text": (
            "📖 <b>Bot üzrə tam bələdçi</b>\n\n"
            "🔥 <b>1. Anketlərə bax</b> — ❤️ layk, 💌 super-layk, 👎 keç, ↩️ geri (VIP), ⚠️ şikayət.\n"
            "👑 <b>2. VIP status</b> — limitsiz baxış, 6 ölkə, Mini App, 10 dost = 7 gün VIP.\n"
            "❤️ <b>3. Mənə kim layk atdı</b> — Mini App siyahısı (VIP).\n"
            "👤 <b>4. Mənim anketim</b> — şəkil, haqqımda (400 simvol), ölkə və şəhər, fasilə.\n"
            "📖 <b>5. Kömək</b> — bütün düymələr üzrə izah.\n"
            "🌐 <b>Язык / Til</b> — dil seçimi."
        ),
        "banned_msg": "🚫 Hesab bloklanıb.\nMüddət: <b>{until}</b>\nSəbəb: {reason}",
        "perm_banned": "ömürlük",
        "nudge_msg": "👋 Anketlərə baxmaq üçün tanışlıq lentini açın.",
    },
}


def t(lang: str, key: str, **kwargs: Any) -> str:
    l = lang if lang in STRINGS else "ru"
    template = STRINGS[l].get(key) or STRINGS["ru"].get(key, key)
    return template.format(**kwargs) if kwargs else template


def all_texts(key: str) -> List[str]:
    return list({STRINGS[l].get(key, "") for l in STRINGS if STRINGS[l].get(key)})


def match_btn(text: str, key: str) -> bool:
    if not text:
        return False
    return text.strip() in all_texts(key)


def country_label(code: str, lang: str) -> str:
    return COUNTRY_LABELS.get(code, {}).get(lang if lang in STRINGS else "ru", code)


def _sync_translate(text: str, target_gt: str) -> str:
    return GoogleTranslator(source="auto", target=target_gt).translate(text)


async def translate_text(text: str, source_lang: str, target_lang: str) -> str:
    if not text or not text.strip():
        return text or ""
    if source_lang == target_lang or target_lang not in GT_LANG_MAP:
        return text
    cached = await db.get_cached_translation(text, target_lang)
    if cached:
        return cached
    try:
        translated = await asyncio.to_thread(_sync_translate, text, GT_LANG_MAP[target_lang])
        if translated:
            await db.save_cached_translation(text, target_lang, translated)
            return translated
    except Exception:
        pass
    return text
