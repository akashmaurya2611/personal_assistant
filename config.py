import os
import secrets

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")


def _flag(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
    SECRET_KEY_FROM_ENV = "SECRET_KEY" in os.environ and bool(os.environ["SECRET_KEY"])

    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", f"sqlite:///{os.path.join(INSTANCE_DIR, 'assistant.db')}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    DEBUG = _flag("FLASK_DEBUG")
    WTF_CSRF_ENABLED = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _flag("SESSION_COOKIE_SECURE")

    ENABLE_TTS = _flag("ENABLE_TTS", default=True)
    TTS_RATE = int(os.environ.get("TTS_RATE", "145"))
    STT_DURATION = int(os.environ.get("STT_DURATION", "5"))
    STT_SAMPLE_RATE = int(os.environ.get("STT_SAMPLE_RATE", "44100"))

    MAX_COMMAND_LENGTH = 1000
    MAX_CHAT_HISTORY = 100


class TestingConfig(Config):
    TESTING = True
    DEBUG = False
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SECRET_KEY = "test-secret-key"
    SECRET_KEY_FROM_ENV = True
    ENABLE_TTS = False
