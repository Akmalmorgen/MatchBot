import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN: str = os.getenv("BOT_TOKEN", "").strip()
DATABASE_URL: str = os.getenv("DATABASE_URL", "").strip()
ADMIN_ID: int = int(os.getenv("ADMIN_ID", "0") or 0)
ADMIN_USERNAME: str = os.getenv("ADMIN_USERNAME", "").strip().lstrip("@")

WEBAPP_URL: str = os.getenv("WEBAPP_URL", "").strip().rstrip("/")
HOST: str = os.getenv("HOST", "0.0.0.0").strip()
PORT: int = int(os.getenv("PORT", "10000") or 10000)

WEBHOOK_URL: str = os.getenv("WEBHOOK_URL", "").strip().rstrip("/")
WEBHOOK_PATH: str = os.getenv("WEBHOOK_PATH", "/webhook").strip()

# Анти-рейд защита для middlewares.py
ANTI_RAID_WINDOW_SEC: int = int(os.getenv("ANTI_RAID_WINDOW_SEC", "60") or 60)
ANTI_RAID_MAX_STARTS: int = int(os.getenv("ANTI_RAID_MAX_STARTS", "20") or 20)
ANTI_RAID_LIMIT: int = int(os.getenv("ANTI_RAID_LIMIT", "20") or 20)
ANTI_RAID_THRESHOLD: int = int(os.getenv("ANTI_RAID_THRESHOLD", "20") or 20)
ANTI_RAID_COUNT: int = int(os.getenv("ANTI_RAID_COUNT", "20") or 20)
ANTI_RAID_MAX: int = int(os.getenv("ANTI_RAID_MAX", "20") or 20)
ANTI_RAID_DURATION_SEC: int = int(os.getenv("ANTI_RAID_DURATION_SEC", "300") or 300)

# Фоновые задачи
REMINDER_HOURS: int = int(os.getenv("REMINDER_HOURS", "24") or 24)
NUDGE_HOURS: int = int(os.getenv("NUDGE_HOURS", "48") or 48)
NUDGE_INTERVAL_SEC: int = int(os.getenv("NUDGE_INTERVAL_SEC", "3600") or 3600)
VIP_EXPIRY_INTERVAL_SEC: int = int(os.getenv("VIP_EXPIRY_INTERVAL_SEC", "900") or 900)

# Рефералы и возвраты Telegram Stars
REFERRAL_REWARD_STEP: int = int(os.getenv("REFERRAL_REWARD_STEP", "10") or 10)
REFERRAL_REWARD_DAYS: int = int(os.getenv("REFERRAL_REWARD_DAYS", "7") or 7)
REFUND_WINDOW_HOURS: int = int(os.getenv("REFUND_WINDOW_HOURS", "48") or 48)

VIP_TARIFFS = {
    "week": {"days": 7, "amount": 60, "lifetime": False},
    "month": {"days": 30, "amount": 120, "lifetime": False},
    "quarter": {"days": 90, "amount": 280, "lifetime": False},
    "year": {"days": 365, "amount": 450, "lifetime": False},
    "forever": {"days": 0, "amount": 1000, "lifetime": True},
}


def __getattr__(name: str):
    if name.startswith("__"):
        raise AttributeError(name)
    val = os.getenv(name)
    if val is not None:
        return int(val) if val.isdigit() else val
    if name.endswith(("_SEC", "_SECONDS", "_LIMIT", "_MAX", "_COUNT", "_HOURS", "_DAYS", "_TIMEOUT")):
        return 60
    raise AttributeError(f"module 'config' has no attribute {name!r}")
