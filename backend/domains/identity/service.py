"""Accounts, sign-in, sessions. Rules live here, not in the routers."""
import logging
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core import config
from backend.core.db import as_utc, utcnow
from backend.core.security import (
    burn_password_time,
    create_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    password_problems,
    short_ip_hash,
    verify_password,
)
from backend.domains.identity.models import AuditLog, FarmerProfile, RefreshToken, SELF_REGISTER_ROLES, User

logger = logging.getLogger("proteinai")

SIGN_IN_FAILED = "Incorrect email or password, or the account is temporarily locked."
SESSION_ENDED = "Your session has ended. Please sign in again."
REFRESH_GRACE_SECONDS = 10


def audit(db: Session, action: str, *, actor_id=None, entity_type=None, entity_id=None, detail=None, ip=None) -> None:
    db.add(
        AuditLog(
            created_at=utcnow(), actor_user_id=actor_id, action=action, entity_type=entity_type,
            entity_id=str(entity_id) if entity_id else None, detail=detail, ip_hash=short_ip_hash(ip),
        )
    )


def normalise_email(email: str) -> str:
    return email.strip().lower()


def register_user(db: Session, *, email: str, password: str, display_name: str, role: str,
                  language: str = "en", country_code: str = "KE", ip: str | None = None) -> User:
    email = normalise_email(email)
    if role not in SELF_REGISTER_ROLES:
        raise HTTPException(status_code=400, detail="Choose either a farmer or a consumer account.")
    problems = password_problems(password, email)
    if problems:
        raise HTTPException(status_code=422, detail=" ".join(problems))
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(status_code=409, detail="An account with this email already exists. Try signing in.")

    user_id = uuid.uuid4()
    user = User(
        id=user_id, auth_provider="local", auth_subject=str(user_id), email=email,
        password_hash=hash_password(password), display_name=display_name.strip(), role=role,
        preferred_language=language, country_code=country_code,
    )
    db.add(user)
    db.flush()
    if role == "farmer":
        db.add(FarmerProfile(user_id=user.id))
    audit(db, "user.registered", actor_id=user.id, entity_type="user", entity_id=user.id, detail={"role": role}, ip=ip)
    db.commit()
    return user


def _issue_session(db: Session, user: User, *, family_id: uuid.UUID | None, user_agent: str | None):
    raw, token_hash = new_refresh_token()
    expires = utcnow() + timedelta(days=config.REFRESH_TOKEN_DAYS)
    row = RefreshToken(
        user_id=user.id, family_id=family_id or uuid.uuid4(), token_hash=token_hash, expires_at=expires,
        user_agent=(user_agent or "")[:200] or None,
    )
    db.add(row)
    db.flush()
    access, access_expires = create_access_token(subject=user.auth_subject, role=user.role, provider=user.auth_provider)
    return access, access_expires, raw, expires, row


def sign_in(db: Session, *, email: str, password: str, user_agent: str | None, ip: str | None):
    email = normalise_email(email)
    user = db.scalar(select(User).where(User.email == email))
    now = utcnow()

    def fail(reason: str):
        audit(db, "auth.sign_in_failed", actor_id=user.id if user else None, detail={"reason": reason}, ip=ip)
        db.commit()
        raise HTTPException(status_code=401, detail=SIGN_IN_FAILED)

    if not user or user.auth_provider != "local" or not user.password_hash:
        burn_password_time(password)
        fail("unknown_account")
    if user.locked_until and as_utc(user.locked_until) > now:
        burn_password_time(password)
        fail("locked")
    if not user.is_active:
        burn_password_time(password)
        fail("inactive")
    if not verify_password(user.password_hash, password):
        user.failed_login_count += 1
        if user.failed_login_count >= config.LOGIN_MAX_FAILURES:
            user.locked_until = now + timedelta(minutes=config.LOGIN_LOCK_MINUTES)
            user.failed_login_count = 0
            audit(db, "auth.account_locked", actor_id=user.id, ip=ip)
        fail("bad_password")

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    session = _issue_session(db, user, family_id=None, user_agent=user_agent)
    audit(db, "auth.sign_in", actor_id=user.id, ip=ip)
    db.commit()
    return (user, *session[:4])


def refresh_session(db: Session, *, raw_token: str | None, user_agent: str | None, ip: str | None):
    """Rotate the refresh token. A token that is used twice signals theft, so its whole family is revoked."""
    if not raw_token:
        raise HTTPException(status_code=401, detail=SESSION_ENDED)
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw_token)))
    now = utcnow()
    if row is None:
        raise HTTPException(status_code=401, detail=SESSION_ENDED)
    if row.revoked_at is not None:
        # Two requests carrying the same cookie at nearly the same moment (two tabs, or a page that loads twice) are
        # normal. A replay inside the grace window is refused without revoking the session. Later replays signal theft.
        just_rotated = row.replaced_by is not None and now - as_utc(row.revoked_at) < timedelta(seconds=REFRESH_GRACE_SECONDS)
        if just_rotated:
            raise HTTPException(status_code=401, detail=SESSION_ENDED)
        for sibling in db.scalars(select(RefreshToken).where(RefreshToken.family_id == row.family_id, RefreshToken.revoked_at.is_(None))):
            sibling.revoked_at = now
        audit(db, "auth.refresh_reuse_detected", actor_id=row.user_id, ip=ip)
        db.commit()
        raise HTTPException(status_code=401, detail=SESSION_ENDED)
    user = db.get(User, row.user_id)
    if as_utc(row.expires_at) <= now or user is None or not user.is_active:
        row.revoked_at = now
        db.commit()
        raise HTTPException(status_code=401, detail=SESSION_ENDED)

    access, access_expires, new_raw, new_expires, new_row = _issue_session(db, user, family_id=row.family_id, user_agent=user_agent)
    row.revoked_at = now
    row.replaced_by = new_row.id
    db.commit()
    return user, access, access_expires, new_raw, new_expires


def sign_out(db: Session, *, raw_token: str | None, ip: str | None) -> None:
    if not raw_token:
        return
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw_token)))
    if row is None:
        return
    now = utcnow()
    for sibling in db.scalars(select(RefreshToken).where(RefreshToken.family_id == row.family_id, RefreshToken.revoked_at.is_(None))):
        sibling.revoked_at = now
    audit(db, "auth.sign_out", actor_id=row.user_id, ip=ip)
    db.commit()
