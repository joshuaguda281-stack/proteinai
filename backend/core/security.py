"""Password hashing, access tokens and refresh tokens.

- Passwords: Argon2id. A raw password is never stored or logged.
- Access tokens: short-lived signed JWTs, sent in the Authorization header.
- Refresh tokens: random strings. Only their SHA-256 hash is stored, so a database leak does not leak sessions.
"""
import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from backend.core import config

logger = logging.getLogger("proteinai")

_hasher = PasswordHasher()  # Argon2id with the library's current default parameters
_JWT_ALGORITHM = "HS256"
_secret_cache: str | None = None

# A short list of very common passwords that meet the length rule. Not exhaustive: length does most of the work.
COMMON_PASSWORDS = {
    "password12", "password123", "password1234", "1234567890", "12345678910", "123456789012", "qwertyuiop",
    "qwerty12345", "qwerty123456", "iloveyou12", "iloveyou123", "welcome123", "welcome1234", "administrator",
    "letmein1234", "letmein12345", "abc1234567", "abcd123456", "abcd1234567", "1q2w3e4r5t", "1qaz2wsx3edc",
    "passw0rd123", "p@ssw0rd123", "changeme123", "proteinai123", "proteinai1234", "kenya12345", "kenya123456",
    "nairobi123", "nairobi1234", "mombasa123", "football123", "monkey12345", "dragon12345", "sunshine123",
    "00000000000", "0123456789", "9876543210", "aaaaaaaaaa", "1111111111", "0000000000",
}


def jwt_secret() -> str:
    """The signing key. Required in production. In development an ephemeral key is generated per process."""
    global _secret_cache
    if config.JWT_SECRET:
        if len(config.JWT_SECRET) < 32:
            raise RuntimeError("JWT_SECRET must be at least 32 characters.")
        return config.JWT_SECRET
    if config.IS_PRODUCTION:
        raise RuntimeError("JWT_SECRET is required when APP_ENV=production.")
    if _secret_cache is None:
        _secret_cache = secrets.token_urlsafe(48)
        logger.warning("JWT_SECRET is not set. Using a temporary key: sign-ins end when the server restarts.")
    return _secret_cache


def check_security_config() -> None:
    """Called at start-up so a bad production configuration stops the app instead of running insecurely."""
    jwt_secret()
    if config.IS_PRODUCTION and config.USSD_ENABLED and not config.USSD_CALLBACK_SECRET:
        raise RuntimeError("USSD_ENABLED is on in production but USSD_CALLBACK_SECRET is not set.")


# ---- passwords ----

def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    if not password_hash:
        return False
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


# Used so a login for an unknown email takes about as long as a real check.
_DUMMY_HASH = _hasher.hash("not-a-real-password")


def burn_password_time(password: str) -> None:
    verify_password(_DUMMY_HASH, password)


def password_problems(password: str, email: str | None = None) -> list[str]:
    problems = []
    if len(password) < config.PASSWORD_MIN_LENGTH:
        problems.append(f"Use at least {config.PASSWORD_MIN_LENGTH} characters.")
    if len(password) > 128:
        problems.append("Use at most 128 characters.")
    lowered = password.lower()
    if lowered in COMMON_PASSWORDS or len(set(lowered)) <= 2:
        problems.append("This password is too common or too simple. Try a longer phrase.")
    if email and lowered == email.lower():
        problems.append("The password must not be your email address.")
    return problems


# ---- access tokens ----

def create_access_token(*, subject: str, role: str, provider: str = "local") -> tuple[str, datetime]:
    expires = datetime.now(timezone.utc) + timedelta(minutes=config.ACCESS_TOKEN_MINUTES)
    token = jwt.encode(
        {"sub": subject, "role": role, "prov": provider, "typ": "access", "iat": datetime.now(timezone.utc), "exp": expires},
        jwt_secret(),
        algorithm=_JWT_ALGORITHM,
    )
    return token, expires


def decode_access_token(token: str) -> dict | None:
    try:
        claims = jwt.decode(token, jwt_secret(), algorithms=[_JWT_ALGORITHM], options={"require": ["exp", "sub"]})
    except jwt.PyJWTError:
        return None
    return claims if claims.get("typ") == "access" else None


# ---- refresh tokens ----

def new_refresh_token() -> tuple[str, str]:
    """Returns (raw token for the cookie, hash for the database)."""
    raw = secrets.token_urlsafe(48)
    return raw, hash_refresh_token(raw)


def hash_refresh_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def short_ip_hash(ip: str | None) -> str | None:
    """A truncated hash of the client address for audit records. The address itself is not stored."""
    if not ip:
        return None
    return hashlib.sha256(f"{jwt_secret()}:{ip}".encode()).hexdigest()[:16]
