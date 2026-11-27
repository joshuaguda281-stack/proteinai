"""Request dependencies: who is calling, and what they may do."""
from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.db import get_db
from backend.domains.identity.models import User
from backend.integrations.auth import get_auth_provider


def _bearer(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    return header[7:].strip() if header.lower().startswith("bearer ") else None


def optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    token = _bearer(request)
    if not token:
        return None
    identity = get_auth_provider().identity_from_token(token)
    if identity is None:
        return None
    user = db.scalar(select(User).where(User.auth_provider == identity.provider, User.auth_subject == identity.subject))
    return user if user and user.is_active else None


def current_user(request: Request, user: User | None = Depends(optional_user)) -> User:
    if user is None:
        raise HTTPException(status_code=401, detail="Please sign in to continue.", headers={"WWW-Authenticate": "Bearer"})
    return user


def require_roles(*roles: str):
    def dependency(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="You do not have permission to do this.")
        return user

    return dependency
