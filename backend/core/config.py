"""Application settings, read from environment variables.

No secret has a default that would be safe to use in production. In development an
ephemeral JWT secret is generated at start-up (see core/security.py).
"""
import os
from pathlib import Path

# Kept as plain module constants because existing code and tests import them.
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
BEDROCK_MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "us.amazon.nova-pro-v1:0")

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


APP_ENV = os.getenv("APP_ENV", "development").strip().lower()  # development | production
IS_PRODUCTION = APP_ENV == "production"

CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()]

# SQLite for the local MVP. Set DATABASE_URL to a postgresql+psycopg:// URL to migrate later.
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{PROJECT_ROOT / 'data' / 'proteinai.db'}")
AUTO_MIGRATE = _bool("AUTO_MIGRATE", not IS_PRODUCTION)

# Authentication
JWT_SECRET = os.getenv("JWT_SECRET", "")
ACCESS_TOKEN_MINUTES = _int("ACCESS_TOKEN_MINUTES", 15)
REFRESH_TOKEN_DAYS = _int("REFRESH_TOKEN_DAYS", 30)
LOGIN_MAX_FAILURES = _int("LOGIN_MAX_FAILURES", 5)
LOGIN_LOCK_MINUTES = _int("LOGIN_LOCK_MINUTES", 15)
PASSWORD_MIN_LENGTH = _int("PASSWORD_MIN_LENGTH", 10)

# Rate limits (requests per client). Anonymous users get lower limits than signed-in users.
RATE_LIMIT_ENABLED = _bool("RATE_LIMIT_ENABLED", True)
TRUST_PROXY_HEADERS = _bool("TRUST_PROXY_HEADERS", False)  # only enable behind a proxy you control
AI_LIMIT_ANON_PER_MIN = _int("AI_LIMIT_ANON_PER_MIN", 30)
AI_LIMIT_ANON_PER_DAY = _int("AI_LIMIT_ANON_PER_DAY", 300)
AI_LIMIT_USER_PER_MIN = _int("AI_LIMIT_USER_PER_MIN", 60)
AI_LIMIT_USER_PER_DAY = _int("AI_LIMIT_USER_PER_DAY", 1000)
AUTH_LIMIT_PER_MIN = _int("AUTH_LIMIT_PER_MIN", 30)

# USSD (Africa's Talking callback). Off by default in production: turn it on only with a callback secret.
USSD_ENABLED = _bool("USSD_ENABLED", not IS_PRODUCTION)
USSD_SERVICE_CODE = os.getenv("USSD_SERVICE_CODE", "").strip()  # one code, or several separated by commas. When set, any other code is refused
USSD_CALLBACK_SECRET = os.getenv("USSD_CALLBACK_SECRET", "").strip()  # sent by the gateway as ?token=...
USSD_ALLOWED_IPS = [ip.strip() for ip in os.getenv("USSD_ALLOWED_IPS", "").split(",") if ip.strip()]  # empty = any
USSD_MAX_CHARS = _int("USSD_MAX_CHARS", 160)  # whole message, including "CON ". Networks allow 160 to 182.
USSD_SESSION_TTL_SECONDS = _int("USSD_SESSION_TTL_SECONDS", 300)
USSD_MAX_SESSIONS = _int("USSD_MAX_SESSIONS", 20000)
USSD_AI_TIMEOUT_SECONDS = _int("USSD_AI_TIMEOUT_SECONDS", 8)
USSD_CACHE_SECONDS = _int("USSD_CACHE_SECONDS", 86400)
USSD_LIMIT_PHONE_PER_MIN = _int("USSD_LIMIT_PHONE_PER_MIN", 30)
USSD_LIMIT_PHONE_PER_DAY = _int("USSD_LIMIT_PHONE_PER_DAY", 500)
USSD_LIMIT_ALL_PER_MIN = _int("USSD_LIMIT_ALL_PER_MIN", 1200)
USSD_LIMIT_ALL_PER_DAY = _int("USSD_LIMIT_ALL_PER_DAY", 100000)
USSD_AI_LIMIT_PHONE_PER_MIN = _int("USSD_AI_LIMIT_PHONE_PER_MIN", 5)
USSD_AI_LIMIT_PHONE_PER_DAY = _int("USSD_AI_LIMIT_PHONE_PER_DAY", 40)
USSD_AI_LIMIT_ALL_PER_MIN = _int("USSD_AI_LIMIT_ALL_PER_MIN", 60)
USSD_AI_LIMIT_ALL_PER_DAY = _int("USSD_AI_LIMIT_ALL_PER_DAY", 3000)
