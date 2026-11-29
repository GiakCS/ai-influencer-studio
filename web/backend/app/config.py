"""Settings read from environment variables (or web/backend/.env)."""
import logging
import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")

logger = logging.getLogger(__name__)


def _bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


# In locale i valori predefiniti (localhost) vanno bene; in cloud no: senza queste variabili
# l'app proverebbe a usare un MongoDB su localhost e cookie senza https.
REQUIRED_IN_CLOUD = ("MONGO_URL", "APP_URL", "JWT_SECRET")


def missing_cloud_settings(env=None) -> list:
    """Variabili obbligatorie mancanti quando l'app gira su Railway (che imposta sempre RAILWAY_*)."""
    env = os.environ if env is None else env
    if not any(key.startswith("RAILWAY_") for key in env):
        return []
    return [name for name in REQUIRED_IN_CLOUD if not env.get(name, "").strip()]


@dataclass
class Settings:
    mongo_url: str = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
    db_name: str = os.environ.get("DB_NAME", "ai_influencer_web")
    app_url: str = os.environ.get("APP_URL", "http://localhost:8000").rstrip("/")
    dev_origins: list = field(
        default_factory=lambda: [
            o.strip() for o in os.environ.get("DEV_ORIGINS", "http://localhost:5173").split(",") if o.strip()
        ]
    )
    jwt_secret: str = os.environ.get("JWT_SECRET", "")
    session_days: int = _int("SESSION_DAYS", 7)

    gemini_api_key: str = os.environ.get("GEMINI_API_KEY", "")
    gemini_image_model: str = os.environ.get("GEMINI_IMAGE_MODEL", "gemini-3.1-flash-image-preview")
    fal_key: str = os.environ.get("FAL_KEY", "")
    fal_video_model: str = os.environ.get("FAL_VIDEO_MODEL", "fal-ai/kling-video/v3/standard/image-to-video")

    stripe_secret_key: str = os.environ.get("STRIPE_SECRET_KEY", "")
    stripe_webhook_secret: str = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
    stripe_price_id: str = os.environ.get("STRIPE_PRICE_ID", "")
    price_cents: int = _int("PRICE_EUR_CENTS", 500)
    billing_disabled: bool = _bool("BILLING_DISABLED")

    monthly_photo_limit: int = _int("MONTHLY_PHOTO_LIMIT", 40)
    monthly_video_limit: int = _int("MONTHLY_VIDEO_LIMIT", 4)
    max_profiles: int = _int("MAX_PROFILES", 10)
    initial_batch: int = _int("INITIAL_BATCH", 10)

    # Blog pubblico di un personaggio (es. Camilla)
    blog_admin_emails: list = field(
        default_factory=lambda: [
            e.strip().lower() for e in os.environ.get("BLOG_ADMIN_EMAILS", "").split(",") if e.strip()
        ]
    )
    blog_character_id: str = os.environ.get("BLOG_CHARACTER_ID", "")
    blog_daily_count: int = _int("BLOG_DAILY_COUNT", 10)
    blog_daily_hour: int = _int("BLOG_DAILY_HOUR", 7)
    blog_timezone: str = os.environ.get("BLOG_TIMEZONE", "Europe/Rome")
    blog_scheduler_enabled: bool = _bool("BLOG_SCHEDULER_ENABLED")
    gemini_text_model: str = os.environ.get("GEMINI_TEXT_MODEL", "gemini-2.5-flash")
    registration_disabled: bool = _bool("REGISTRATION_DISABLED")

    # App Meta con "Instagram API con login Instagram" (developers.facebook.com)
    instagram_app_id: str = os.environ.get("INSTAGRAM_APP_ID", "")
    instagram_app_secret: str = os.environ.get("INSTAGRAM_APP_SECRET", "")

    frontend_dist: Path = Path(os.environ.get("FRONTEND_DIST", BACKEND_DIR.parent / "frontend" / "dist"))

    def __post_init__(self):
        if not self.jwt_secret:
            # Fine for a local demo: sessions just end when the server restarts
            self.jwt_secret = secrets.token_urlsafe(48)
            logger.warning("JWT_SECRET non impostato: le sessioni scadranno al riavvio del server")

    @property
    def secure_cookies(self) -> bool:
        return urlparse(self.app_url).scheme == "https"

    @property
    def allowed_origins(self) -> set:
        return {self.app_url, *self.dev_origins}


settings = Settings()
