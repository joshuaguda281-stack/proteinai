"""Africa's Talking USSD callback: POST /api/ussd.

The gateway posts form fields (sessionId, serviceCode, phoneNumber, text) and expects plain text that starts with
"CON " (keep the session open) or "END " (close it). It does not sign its requests, so this endpoint is protected by a
secret in the callback URL (?token=...), an optional IP allow-list, a service-code check, field validation and rate limits.
Once past those checks it always answers HTTP 200 with a short message, because gateways handle error codes badly.
"""
import hashlib
import hmac
import logging
import re
from fastapi import APIRouter, Form, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from backend.core import config
from backend.core.ratelimit import client_key, limiter
from backend.domains.ussd import guidance
from backend.domains.ussd.menu import EXPIRED, RESTARTED, Reply, main_screen, step
from backend.domains.ussd.session import SessionStore, UssdSession

router = APIRouter(tags=["ussd"])
logger = logging.getLogger("proteinai")
store = SessionStore(ttl=config.USSD_SESSION_TTL_SECONDS, max_sessions=config.USSD_MAX_SESSIONS)

SESSION_ID = re.compile(r"^[A-Za-z0-9._\-]{1,64}$")
SERVICE_CODE = re.compile(r"^[0-9*#]{1,20}$")
PHONE = re.compile(r"^\+?[0-9]{7,15}$")
TEXT = re.compile(r"^[0-9*]{0,200}$")  # only digits and the "*" separator. Anything else is not a menu answer.
MAX_STEPS = 30
MAX_BODY_BYTES = 4096


def _log(session_id: str, status: str, steps: int = 0, kind: str = "-") -> None:
    """One line per request: the session id (validated, so safe to print), what happened and the reply type. Never the phone number or the text."""
    logger.info("ussd session=%s step=%d status=%s reply=%s", session_id, steps, status, kind)


class _RedactToken(logging.Filter):
    """The gateway can only authenticate through the callback URL, and uvicorn's access log prints that URL. Hide the token."""
    _pattern = re.compile(r"([?&]token=)[^&\s\"]*")

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(self._pattern.sub(r"\1[hidden]", a) if isinstance(a, str) else a for a in record.args)
        if isinstance(record.msg, str):
            record.msg = self._pattern.sub(r"\1[hidden]", record.msg)
        return True


logging.getLogger("uvicorn.access").addFilter(_RedactToken())


def _reply(reply: Reply) -> PlainTextResponse:
    return PlainTextResponse(reply.render())


def _end(message: str) -> PlainTextResponse:
    return _reply(Reply("END", message))


@router.post("/ussd")
async def ussd_callback(
    request: Request,
    sessionId: str = Form(default=""),
    serviceCode: str = Form(default=""),
    phoneNumber: str = Form(default=""),
    text: str = Form(default=""),
    token: str = Query(default="", max_length=200),
):
    if not config.USSD_ENABLED:
        raise HTTPException(status_code=404, detail="Not found.")
    if config.USSD_ALLOWED_IPS and client_key(request) not in config.USSD_ALLOWED_IPS:
        raise HTTPException(status_code=403, detail="Forbidden.")
    if config.USSD_CALLBACK_SECRET and not hmac.compare_digest(token.encode(), config.USSD_CALLBACK_SECRET.encode()):
        raise HTTPException(status_code=403, detail="Forbidden.")
    try:
        if int(request.headers.get("content-length", "0") or 0) > MAX_BODY_BYTES:
            _log("-", "rejected_too_large")
            return _end("Invalid request.")
    except ValueError:
        _log("-", "rejected_bad_length")
        return _end("Invalid request.")
    sessionId, serviceCode, phoneNumber, text = sessionId.strip(), serviceCode.strip(), phoneNumber.strip(), text.strip()
    if not (SESSION_ID.match(sessionId) and SERVICE_CODE.match(serviceCode) and PHONE.match(phoneNumber) and TEXT.match(text)):
        _log("-", "rejected_invalid_fields")  # the id is not printed: it failed validation and could be anything
        return _end("Invalid request.")
    allowed_codes = [c.strip() for c in config.USSD_SERVICE_CODE.split(",") if c.strip()]  # several codes can share one callback
    if allowed_codes and serviceCode not in allowed_codes:
        _log(sessionId, "rejected_service_code")
        return _end("This service is not available on this code.")
    inputs = text.split("*") if text else []
    if len(inputs) > MAX_STEPS:
        store.delete(sessionId)
        _log(sessionId, "rejected_too_long", len(inputs), "END")
        return _end("This session is too long. Please dial again.")

    phone_key = hashlib.sha256(phoneNumber.encode()).hexdigest()[:24]
    if (limiter.check(f"ussd:p:{phone_key}", config.USSD_LIMIT_PHONE_PER_MIN, config.USSD_LIMIT_PHONE_PER_DAY)
            or limiter.check("ussd:all", config.USSD_LIMIT_ALL_PER_MIN, config.USSD_LIMIT_ALL_PER_DAY)):
        store.delete(sessionId)
        _log(sessionId, "rate_limited", len(inputs), "END")
        return _end("Too many requests. Please try again later.")

    async def ask(topic: str, protein: str | None) -> str:
        return await guidance.get_guidance(topic, protein, phone_key)

    try:
        session = store.get(sessionId)
        if session is not None and session.owner != phone_key:
            session = None  # a session id can only be used by the phone that started it
        status = "ok"
        if not inputs:  # a fresh dial
            status = "new"
            session = UssdSession(id=sessionId, owner=phone_key)
            reply = main_screen()
        elif session is None:  # input for a session we do not know: it expired or the server restarted
            session = UssdSession(id=sessionId, owner=phone_key)
            status = "expired"
            reply = main_screen(EXPIRED)
            session.steps = len(inputs)
        elif len(inputs) == session.steps and session.last:  # the gateway repeated a request: resend, do not advance
            _log(sessionId, "repeat", len(inputs), session.last[:3])
            return PlainTextResponse(session.last)
        elif len(inputs) != session.steps + 1:  # out of step with what we have seen
            session = UssdSession(id=sessionId, owner=phone_key)
            status = "restarted"
            reply = main_screen(RESTARTED)
            session.steps = len(inputs)
        else:
            reply = await step(session, inputs[-1], ask)
            session.steps = len(inputs)
        _log(sessionId, status, len(inputs), reply.kind)
        if reply.kind == "END":
            store.delete(sessionId)
        else:
            session.last = reply.render()
            store.put(session)
        return _reply(reply)
    except Exception:  # noqa: BLE001 - the caller always gets a clean message, never a stack trace
        logger.exception("USSD request failed (session %s)", sessionId)
        store.delete(sessionId)
        return _end("Service error. Please try again later.")
