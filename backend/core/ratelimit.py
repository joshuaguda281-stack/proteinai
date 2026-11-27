"""In-memory sliding-window rate limiter.

Good enough for one server process. If the app is ever run as several processes, move the counters to a shared store.
"""
import threading
import time
from collections import deque

from fastapi import HTTPException, Request

from backend.core import config
from backend.core.security import decode_access_token


class RateLimiter:
    def __init__(self):
        self.enabled = config.RATE_LIMIT_ENABLED
        self._hits: dict[str, deque] = {}
        self._lock = threading.Lock()

    def reset(self):
        with self._lock:
            self._hits.clear()

    def check(self, key: str, per_min: int, per_day: int, now: float | None = None) -> int | None:
        """Record a hit. Returns None if allowed, or the number of seconds to wait."""
        if not self.enabled:
            return None
        now = time.monotonic() if now is None else now
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and now - hits[0] > 86400:
                hits.popleft()
            day_count = len(hits)
            minute_count = sum(1 for t in reversed(hits) if now - t <= 60)
            if minute_count >= per_min:
                oldest_in_minute = [t for t in hits if now - t <= 60][0]
                return max(1, int(60 - (now - oldest_in_minute)) + 1)
            if day_count >= per_day:
                return max(1, int(86400 - (now - hits[0])) + 1)
            hits.append(now)
            if len(self._hits) > 20000:  # keep memory bounded
                for k in [k for k, v in self._hits.items() if not v or now - v[-1] > 86400][:5000]:
                    self._hits.pop(k, None)
            return None


limiter = RateLimiter()


def client_key(request: Request) -> str:
    if config.TRUST_PROXY_HEADERS:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def bearer_claims(request: Request) -> dict | None:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return decode_access_token(header[7:].strip())
    return None


def _reject(wait: int):
    raise HTTPException(
        status_code=429,
        detail="Too many requests. Please wait a moment and try again.",
        headers={"Retry-After": str(wait)},
    )


def ai_rate_limit(request: Request):
    """Dependency for AI endpoints. Signed-in users get higher limits than anonymous ones."""
    claims = bearer_claims(request)
    if claims:
        key, per_min, per_day = f"ai:u:{claims['sub']}", config.AI_LIMIT_USER_PER_MIN, config.AI_LIMIT_USER_PER_DAY
    else:
        key, per_min, per_day = f"ai:ip:{client_key(request)}", config.AI_LIMIT_ANON_PER_MIN, config.AI_LIMIT_ANON_PER_DAY
    wait = limiter.check(key, per_min, per_day)
    if wait:
        _reject(wait)


def auth_rate_limit(request: Request):
    wait = limiter.check(f"auth:ip:{client_key(request)}", config.AUTH_LIMIT_PER_MIN, config.AUTH_LIMIT_PER_MIN * 20)
    if wait:
        _reject(wait)
