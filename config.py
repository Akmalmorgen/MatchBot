import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN: str = os.getenv("BOT_TOKEN", "").strip()
DATABASE_URL: str = os.getenv("DATABASE_URL", "").strip()
ADMIN_ID: int = int(os.getenv("ADMIN_ID", "0").strip() or "0")
ADMIN_USERNAME: str = os.getenv("ADMIN_USERNAME", "").strip().lstrip("@")
WEBAPP_URL: str = os.getenv("WEBAPP_URL", "").strip().rstrip("/")
PORT: int = int(os.getenv("PORT", "10000").strip() or "10000")

SUPPORTED_LANGS = ("ru", "uz", "kz", "kg", "tm", "az")
LANG_TO_COUNTRY = {
    "ru": "RU",
    "uz": "UZ",
    "kz": "KZ",
    "kg": "KG",
    "tm": "TM",
    "az": "AZ",
}
COUNTRY_TO_LANG = {v: k for k, v in LANG_TO_COUNTRY.items()}

COUNTRY_CAPITALS = {
    "RU": ("Москва", "Moscow", "Мәскеу"),
    "UZ": ("Ташкент", "Toshkent", "Tashkent"),
    "KZ": ("Астана", "Astana", "Алматы", "Almaty"),
    "KG": ("Бишкек", "Bishkek"),
    "TM": ("Ашхабад", "Ashgabat", "Aşgabat"),
    "AZ": ("Баку", "Baku", "Bakı"),
}

NEIGHBOR_COUNTRIES = {
    "UZ": ["KZ", "KG", "TM", "RU", "AZ"],
    "KZ": ["UZ", "KG", "RU", "TM", "AZ"],
    "KG": ["KZ", "UZ", "TM", "RU", "AZ"],
    "TM": ["UZ", "KZ", "AZ", "KG", "RU"],
    "AZ": ["RU", "KZ", "TM", "UZ", "KG"],
    "RU": ["KZ", "UZ", "KG", "AZ", "TM"],
}

VIP_TARIFFS = {
    "week": {"days": 7, "amount": 60, "lifetime": False},
    "month": {"days": 30, "amount": 120, "lifetime": False},
    "quarter": {"days": 90, "amount": 280, "lifetime": False},
    "year": {"days": 365, "amount": 450, "lifetime": False},
    "forever": {"days": 0, "amount": 1000, "lifetime": True},
}

REF_REQUIRED = 10
REF_REWARD_DAYS = 7
MALE_DAILY_LIMIT = 10
FEMALE_DAILY_LIMIT = 25
ANTI_RAID_THRESHOLD = 20
ANTI_RAID_WINDOW_SEC = 60
