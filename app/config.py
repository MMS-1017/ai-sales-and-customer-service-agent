import os
from typing import Any

from dotenv import load_dotenv
from flask import current_app, has_app_context

load_dotenv()

class Config:
    SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "dev-secret-key")

    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL")
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    CHROMA_PATH = os.path.abspath(os.getenv("CHROMA_PATH"))

    GROQ_API_KEY = os.getenv("GROQ_API_KEY")
    GROQ_MODEL = os.getenv("GROQ_MODEL")
    GROQ_VISION_MODEL = os.getenv("GROQ_VISION_MODEL")
    GROQ_STT_MODEL = os.getenv("GROQ_STT_MODEL")

    LLM_TIMEOUT_SECONDS = os.getenv("LLM_TIMEOUT_SECONDS")
    LLM_MAX_RETRIES = os.getenv("LLM_MAX_RETRIES")

    EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL")

    FACEBOOK_VERIFY_TOKEN = os.getenv("FACEBOOK_VERIFY_TOKEN")
    FACEBOOK_PAGE_ACCESS_TOKEN = os.getenv("FACEBOOK_PAGE_ACCESS_TOKEN")
    FACEBOOK_PAGE_ID = os.getenv("FACEBOOK_PAGE_ID")
    FACEBOOK_APP_SECRET = os.getenv("FACEBOOK_APP_SECRET")
    FACEBOOK_GRAPH_VERSION = os.getenv("FACEBOOK_GRAPH_VERSION")

    WAHA_BASE_URL = os.getenv("WAHA_BASE_URL")
    WAHA_API_KEY = os.getenv("WAHA_API_KEY")
    WAHA_SESSION = os.getenv("WAHA_SESSION")
    WAHA_WEBHOOK_SECRET = os.getenv("WAHA_WEBHOOK_SECRET")

    # Media storage and processing
    MEDIA_STORAGE_DIR = os.getenv("MEDIA_STORAGE_DIR")
    MEDIA_MAX_IMAGE_MB = os.getenv("MEDIA_MAX_IMAGE_MB")
    MEDIA_MAX_AUDIO_MB = os.getenv("MEDIA_MAX_AUDIO_MB")
    MAX_CONTENT_LENGTH = os.getenv("MAX_CONTENT_LENGTH")

    # Webhook security, deduplication & execution mode
    REQUIRE_WEBHOOK_SECRETS = os.getenv("REQUIRE_WEBHOOK_SECRETS")
    WEBHOOK_ASYNC_PROCESSING = os.getenv("WEBHOOK_ASYNC_PROCESSING")
    WEBHOOK_ASYNC_MAX_WORKERS = os.getenv("WEBHOOK_ASYNC_MAX_WORKERS")
    DEDUP_MAX_SIZE = os.getenv("DEDUP_MAX_SIZE")
    DEDUP_TTL_SECONDS = os.getenv("DEDUP_TTL_SECONDS")

    # Admin panel credentials and authentication
    ADMIN_USERNAME = os.getenv("ADMIN_USERNAME")
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")
    ADMIN_AUTH_ENABLED = os.getenv("ADMIN_AUTH_ENABLED")

    # Timezone used for displaying timestamps in the admin UI.
    DISPLAY_TIMEZONE = os.getenv("DISPLAY_TIMEZONE")


def get_config(key: str, default: Any = None) -> Any:
    """Read configuration from Flask current_app.config when available, else Config."""
    if has_app_context() and key in current_app.config:
        return current_app.config[key]
    return getattr(Config, key, default)
