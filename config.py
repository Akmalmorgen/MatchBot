import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN: str = os.getenv("BOT_TOKEN", "").strip()
DATABASE_URL: str = os.getenv("DATABASE_URL", "").strip()
ADMIN_ID: int = int(os.getenv("ADMIN_ID", "0"))
ADMIN_USERNAME: str = os.getenv("ADMIN_USERNAME", "").lstrip("@").strip()
WEBAPP_URL: str = os.getenv("WEBAPP_URL", "").rstrip("/").strip()
PORT: int = int(os.getenv("PORT", "10000"))

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is not set in environment variables!")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is not set in environment variables!")
