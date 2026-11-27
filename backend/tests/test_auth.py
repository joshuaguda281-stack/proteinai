"""Authentication, sessions, lockout and audit."""
import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.core import config, db as database
from backend.core.security import hash_password, jwt_secret
from backend.domains.identity.models import AuditLog, FarmerProfile, RefreshToken, User

GOOD_PASSWORD = "correct horse battery"


@pytest.fixture
def client(app_client):
    return app_client


def register(client, email="amina@example.com", role="farmer", password=GOOD_PASSWORD, **extra):
    return client.post("/api/v1/auth/register", json={"email": email, "password": password, "display_name": "Amina", "role": role, **extra})


def login(client, email="amina@example.com", password=GOOD_PASSWORD):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def make_user(role, email, password=GOOD_PASSWORD, **extra):
    uid = uuid.uuid4()
    with database.SessionLocal() as s:
        s.add(User(id=uid, auth_provider="local", auth_subject=str(uid), email=email, password_hash=hash_password(password),
                   display_name=role.title(), role=role, country_code="KE", **extra))
        s.commit()
    return uid


# ---------- registration ----------

def test_register_farmer_creates_profile_and_returns_token(client):
    r = register(client)
    assert r.status_code == 201
    body = r.json()
    assert body["user"]["role"] == "farmer" and body["user"]["email"] == "amina@example.com"
    assert body["token_type"] == "bearer" and body["access_token"]
    with database.SessionLocal() as s:
        user = s.scalar(select(User).where(User.email == "amina@example.com"))
        assert s.scalar(select(FarmerProfile).where(FarmerProfile.user_id == user.id)) is not None


def test_register_consumer_has_no_farmer_profile(client):
    register(client, "sam@example.com", role="consumer")
    with database.SessionLocal() as s:
        assert s.scalar(select(FarmerProfile)) is None


@pytest.mark.parametrize("role", ["admin", "reviewer", "superuser"])
def test_cannot_self_register_privileged_roles(client, role):
    assert register(client, role=role).status_code == 422
    with database.SessionLocal() as s:
        assert s.scalar(select(User)) is None


def test_weak_passwords_rejected(client):
    assert register(client, password="short").status_code == 422
    assert register(client, password="password123").status_code == 422  # common
    assert register(client, password="aaaaaaaaaaaa").status_code == 422  # trivial
    assert register(client, email="x@example.com", password="x@example.com").status_code == 422


def test_duplicate_email_rejected_case_insensitively(client):
    assert register(client).status_code == 201
    assert register(client, email="AMINA@Example.com").status_code == 409


def test_register_rejects_bad_email_and_unavailable_country(client):
    assert register(client, email="not-an-email").status_code == 422
    assert register(client, email="a@example.com", country_code="ZZ").status_code == 400


def test_password_is_hashed_with_argon2_and_not_in_audit_log(client):
    register(client)
    with database.SessionLocal() as s:
        user = s.scalar(select(User))
        assert user.password_hash.startswith("$argon2id$") and GOOD_PASSWORD not in user.password_hash
        for row in s.scalars(select(AuditLog)):
            assert GOOD_PASSWORD not in str(row.detail)


# ---------- sign-in ----------

def test_login_success_sets_http_only_strict_cookie(client):
    register(client)
    r = login(client)
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "proteinai_refresh=" in cookie and "httponly" in cookie and "samesite=strict" in cookie
    assert "refresh_token" not in r.json()  # the refresh token is never in the JSON body


def test_login_failures_give_one_message_whether_or_not_the_account_exists(client):
    register(client)
    wrong = login(client, password="wrong password here")
    unknown = login(client, email="nobody@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["detail"] == unknown.json()["detail"]


def test_login_is_case_insensitive_on_email(client):
    register(client)
    assert login(client, email="Amina@EXAMPLE.com").status_code == 200


def test_account_locks_after_repeated_failures_then_recovers(client, monkeypatch):
    monkeypatch.setattr(config, "LOGIN_MAX_FAILURES", 3)
    register(client)
    for _ in range(3):
        assert login(client, password="wrong password here").status_code == 401
    assert login(client).status_code == 401  # correct password, but locked
    with database.SessionLocal() as s:
        user = s.scalar(select(User))
        assert user.locked_until is not None
        user.locked_until = datetime.now(timezone.utc) - timedelta(minutes=1)  # lock expires
        s.commit()
    assert login(client).status_code == 200


def test_inactive_user_cannot_sign_in(client):
    register(client)
    with database.SessionLocal() as s:
        s.scalar(select(User)).is_active = False
        s.commit()
    assert login(client).status_code == 401


# ---------- tokens ----------

def test_me_requires_a_valid_token(client):
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers=auth("garbage")).status_code == 401
    token = register(client).json()["access_token"]
    me = client.get("/api/v1/auth/me", headers=auth(token))
    assert me.status_code == 200 and me.json()["email"] == "amina@example.com"


def test_expired_and_forged_tokens_are_rejected(client):
    uid = make_user("farmer", "f@example.com")
    now = datetime.now(timezone.utc)
    expired = jwt.encode({"sub": str(uid), "prov": "local", "typ": "access", "exp": now - timedelta(minutes=1)}, jwt_secret(), algorithm="HS256")
    forged = jwt.encode({"sub": str(uid), "prov": "local", "typ": "access", "exp": now + timedelta(minutes=5)}, "x" * 40, algorithm="HS256")
    wrong_type = jwt.encode({"sub": str(uid), "prov": "local", "typ": "refresh", "exp": now + timedelta(minutes=5)}, jwt_secret(), algorithm="HS256")
    for token in (expired, forged, wrong_type):
        assert client.get("/api/v1/auth/me", headers=auth(token)).status_code == 401


def test_token_for_unknown_user_is_rejected(client):
    token, _ = __import__("backend.core.security", fromlist=["x"]).create_access_token(subject=str(uuid.uuid4()), role="farmer")
    assert client.get("/api/v1/auth/me", headers=auth(token)).status_code == 401


# ---------- refresh rotation ----------

def _age_revoked_tokens(seconds):
    """Pretend the rotation happened `seconds` ago."""
    with database.SessionLocal() as s:
        for row in s.scalars(select(RefreshToken).where(RefreshToken.revoked_at.is_not(None))):
            row.revoked_at = datetime.now(timezone.utc) - timedelta(seconds=seconds)
        s.commit()


def test_refresh_rotates_the_token(client):
    register(client)
    first_cookie = client.cookies.get("proteinai_refresh")
    r = client.post("/api/v1/auth/refresh")
    assert r.status_code == 200 and r.json()["access_token"]
    second_cookie = client.cookies.get("proteinai_refresh")
    assert second_cookie and second_cookie != first_cookie


def test_replaying_an_old_refresh_token_later_is_treated_as_theft(client):
    register(client)
    first_cookie = client.cookies.get("proteinai_refresh")
    client.post("/api/v1/auth/refresh")
    _age_revoked_tokens(60)  # well outside the grace window
    thief = TestClient(client.app)
    thief.cookies.set("proteinai_refresh", first_cookie)
    assert thief.post("/api/v1/auth/refresh").status_code == 401
    assert client.post("/api/v1/auth/refresh").status_code == 401  # the whole session family was revoked


def test_a_near_simultaneous_replay_is_refused_but_does_not_end_the_session(client):
    """Two tabs, or a page that loads twice, can send the same cookie at once. That must not sign the user out."""
    register(client)
    first_cookie = client.cookies.get("proteinai_refresh")
    assert client.post("/api/v1/auth/refresh").status_code == 200
    second = TestClient(client.app)
    second.cookies.set("proteinai_refresh", first_cookie)
    assert second.post("/api/v1/auth/refresh").status_code == 401  # the stale request is refused...
    assert client.post("/api/v1/auth/refresh").status_code == 200  # ...but the real session carries on


def test_refresh_without_cookie_fails(client):
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_logout_revokes_the_session(client):
    register(client)
    assert client.post("/api/v1/auth/logout").status_code == 204
    other = TestClient(client.app)
    assert other.post("/api/v1/auth/refresh").status_code == 401


def test_only_a_hash_of_the_refresh_token_is_stored(client):
    register(client)
    raw = client.cookies.get("proteinai_refresh")
    with database.SessionLocal() as s:
        stored = s.scalar(select(RefreshToken))
        assert raw not in stored.token_hash and len(stored.token_hash) == 64 and stored.token_hash != raw


def test_expired_refresh_token_fails(client):
    register(client)
    with database.SessionLocal() as s:
        s.scalar(select(RefreshToken)).expires_at = datetime.now(timezone.utc) - timedelta(days=1)
        s.commit()
    assert client.post("/api/v1/auth/refresh").status_code == 401


# ---------- audit ----------

def test_security_events_are_audited(client):
    register(client)
    login(client, password="wrong password here")
    client.post("/api/v1/auth/logout")
    with database.SessionLocal() as s:
        actions = {a.action for a in s.scalars(select(AuditLog))}
    assert {"user.registered", "auth.sign_in", "auth.sign_in_failed", "auth.sign_out"} <= actions


def test_a_non_secret_session_marker_lets_the_page_know_whether_to_try_refreshing(client):
    r = register(client)
    cookies = r.headers.get_list("set-cookie")
    marker = next(c for c in cookies if c.startswith("proteinai_has_session="))
    refresh = next(c for c in cookies if c.startswith("proteinai_refresh="))
    assert "httponly" not in marker.lower() and "httponly" in refresh.lower()  # the page can read the marker, never the token
    assert marker.split(";")[0] == "proteinai_has_session=1"  # holds no secret
    out = client.post("/api/v1/auth/logout")
    assert any(c.startswith("proteinai_has_session=") and "max-age=0" in c.lower() for c in out.headers.get_list("set-cookie"))
