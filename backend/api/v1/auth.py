from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.api.deps import current_user
from backend.core import config
from backend.core.db import get_db
from backend.core.ratelimit import auth_rate_limit, client_key
from backend.domains.geography.models import Country
from backend.domains.identity import service
from backend.domains.identity.models import User

# Only the endpoints that check a password or create an account are rate limited. Refresh and logout use a secret
# cookie, so they are not guessable, and limiting them would lock people out at venues where many share one address.
router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE = "proteinai_refresh"
# A non-secret marker the page can read. It only says "a session may exist", so the page does not call /auth/refresh
# (and log a 401) for every anonymous visitor. It grants nothing.
SESSION_MARKER_COOKIE = "proteinai_has_session"
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class RegisterIn(BaseModel):
    email: str = Field(max_length=254, pattern=EMAIL_PATTERN)
    password: str = Field(min_length=1, max_length=128)
    display_name: str = Field(min_length=1, max_length=120)
    role: Literal["farmer", "consumer"] = "consumer"  # reviewer and admin accounts are never self-registered
    preferred_language: Literal["en", "sw"] = "en"
    country_code: str = Field(default="KE", min_length=2, max_length=2)


class SignInIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    id: str
    email: str | None
    display_name: str
    role: str
    preferred_language: str
    country_code: str | None

    @classmethod
    def of(cls, user: User) -> "UserOut":
        return cls(id=str(user.id), email=user.email, display_name=user.display_name, role=user.role,
                   preferred_language=user.preferred_language, country_code=user.country_code)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserOut


def _set_refresh_cookie(response: Response, raw: str, expires: datetime) -> None:
    # HttpOnly keeps the token away from page scripts. SameSite=Strict stops other sites from triggering a refresh.
    # Path is "/" so it still works when the app is served behind a path prefix such as /ports/8010/.
    response.set_cookie(
        REFRESH_COOKIE, raw, httponly=True, secure=config.IS_PRODUCTION, samesite="strict", path="/",
        max_age=config.REFRESH_TOKEN_DAYS * 86400,
    )
    response.set_cookie(
        SESSION_MARKER_COOKIE, "1", httponly=False, secure=config.IS_PRODUCTION, samesite="strict", path="/",
        max_age=config.REFRESH_TOKEN_DAYS * 86400,
    )


@router.post("/register", status_code=201, response_model=TokenOut, dependencies=[Depends(auth_rate_limit)])
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    country = db.get(Country, body.country_code.upper())
    if country is None or not country.is_enabled:
        raise HTTPException(status_code=400, detail="ProteinAI is not available in that country yet.")
    service.register_user(
        db, email=body.email, password=body.password, display_name=body.display_name, role=body.role,
        language=body.preferred_language, country_code=country.code, ip=client_key(request),
    )
    user, access, access_expires, raw, refresh_expires = service.sign_in(
        db, email=body.email, password=body.password, user_agent=request.headers.get("user-agent"), ip=client_key(request)
    )
    _set_refresh_cookie(response, raw, refresh_expires)
    return TokenOut(access_token=access, expires_at=access_expires, user=UserOut.of(user))


@router.post("/login", response_model=TokenOut, dependencies=[Depends(auth_rate_limit)])
def login(body: SignInIn, request: Request, response: Response, db: Session = Depends(get_db)):
    user, access, access_expires, raw, refresh_expires = service.sign_in(
        db, email=body.email, password=body.password, user_agent=request.headers.get("user-agent"), ip=client_key(request)
    )
    _set_refresh_cookie(response, raw, refresh_expires)
    return TokenOut(access_token=access, expires_at=access_expires, user=UserOut.of(user))


@router.post("/refresh", response_model=TokenOut)
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    user, access, access_expires, raw, refresh_expires = service.refresh_session(
        db, raw_token=request.cookies.get(REFRESH_COOKIE), user_agent=request.headers.get("user-agent"), ip=client_key(request)
    )
    _set_refresh_cookie(response, raw, refresh_expires)
    return TokenOut(access_token=access, expires_at=access_expires, user=UserOut.of(user))


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    service.sign_out(db, raw_token=request.cookies.get(REFRESH_COOKIE), ip=client_key(request))
    response.delete_cookie(REFRESH_COOKIE, path="/")
    response.delete_cookie(SESSION_MARKER_COOKIE, path="/")
    response.status_code = 204
    return response


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return UserOut.of(user)
