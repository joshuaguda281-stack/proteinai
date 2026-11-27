"""AI guidance for USSD: cached, limited, time-boxed.

Questions are fixed by the menu, so answers are cached and shared. That bounds cost and gives instant replies after the first.
A slow model call is not cancelled when the caller times out: it finishes in the background and fills the cache, so a retry works.
"""
import asyncio
import logging
import time
from backend.ai import orchestrator
from backend.ai.capabilities.ussd import run_ussd_guidance
from backend.core import config
from backend.core.ratelimit import limiter

logger = logging.getLogger("proteinai")


class GuidanceUnavailable(Exception):
    """The model failed or was too slow. Nothing is made up in its place."""


class GuidanceLimited(Exception):
    """A usage limit was reached."""


_cache: dict[tuple, tuple[float, str]] = {}
_inflight: dict[tuple, asyncio.Task] = {}


def clear() -> None:
    _cache.clear()
    _inflight.clear()


async def _generate(key: tuple) -> str:
    topic, protein = key
    result = await orchestrator.execute("ussd.guide", user_id=None, handler=lambda: run_ussd_guidance(topic, protein))
    text = result["guidance"]
    _cache[key] = (time.monotonic(), text)
    return text


def _done(key: tuple, task: asyncio.Task) -> None:
    _inflight.pop(key, None)
    if not task.cancelled() and task.exception():  # read it so Python does not warn about an unretrieved error
        logger.warning("USSD guidance failed: %s", type(task.exception()).__name__)


async def get_guidance(topic: str, protein: str | None, phone_key: str) -> str:
    key = (topic, protein)
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < config.USSD_CACHE_SECONDS:
        return hit[1]
    task = _inflight.get(key)
    if task is None:
        if (limiter.check(f"ussd:ai:p:{phone_key}", config.USSD_AI_LIMIT_PHONE_PER_MIN, config.USSD_AI_LIMIT_PHONE_PER_DAY)
                or limiter.check("ussd:ai:all", config.USSD_AI_LIMIT_ALL_PER_MIN, config.USSD_AI_LIMIT_ALL_PER_DAY)):
            raise GuidanceLimited()
        task = asyncio.ensure_future(_generate(key))
        _inflight[key] = task
        task.add_done_callback(lambda t, k=key: _done(k, t))
    try:
        return await asyncio.wait_for(asyncio.shield(task), timeout=config.USSD_AI_TIMEOUT_SECONDS)
    except Exception as exc:  # timeout, Bedrock error, bad model output: all become "not available"
        raise GuidanceUnavailable() from exc
