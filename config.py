"""Environment-based configuration. Never commit .env."""
import os
from pathlib import Path
from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")

def flag(name, default=False):
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes")

class Settings:
    db = Path(os.getenv("DATABASE_PATH", str(BASE / "data" / "veltrix.db")))
    key = os.getenv("GROQ_API_KEY", "").strip()
    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b").strip()
    demo = flag("DEMO_MODE", not bool(key))
    telegram_token = os.getenv("TELEGRAM_TOKEN", "").strip()
    telegram_mode = os.getenv("TELEGRAM_MODE", "off").strip().lower()
    invite = os.getenv("APP_ACCESS_CODE", "").strip()
    secure_cookie = flag("SECURE_COOKIE", False)
    max_per_minute = int(os.getenv("MAX_REQUESTS_PER_MINUTE", "8"))
    max_per_day = int(os.getenv("MAX_REQUESTS_PER_DAY", "150"))
    max_file_bytes = 3 * 1024 * 1024
    def validate(self):
        if not self.demo and not self.key:
            raise RuntimeError("Set GROQ_API_KEY or enable DEMO_MODE.")
        if not self.demo and not self.invite:
            raise RuntimeError("Set APP_ACCESS_CODE to restrict access to the live API.")
        if self.telegram_mode not in ("off", "polling"):
            raise RuntimeError("TELEGRAM_MODE must be off or polling.")
        if self.telegram_mode == "polling" and not self.telegram_token:
            raise RuntimeError("TELEGRAM_TOKEN is required for polling.")
        if self.max_per_minute < 1 or self.max_per_day < 1:
            raise RuntimeError("Request limits must be positive.")
