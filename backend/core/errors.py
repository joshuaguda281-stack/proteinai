"""Consistent error bodies.

Existing clients read `detail`, so it is kept. A structured `error` object is added next to it.
"""
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

_CODES = {
    400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found", 409: "conflict",
    413: "too_large", 415: "unsupported_media_type", 422: "validation_error", 423: "locked",
    429: "rate_limited", 502: "upstream_error", 503: "unavailable",
}


def _body(status: int, detail, extra=None) -> dict:
    message = detail if isinstance(detail, str) else "The request could not be processed."
    error = {"code": _CODES.get(status, "error"), "message": message}
    if extra:
        error["details"] = extra
    return {"detail": detail, "error": error}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def http_error(_request: Request, exc: StarletteHTTPException):
        return JSONResponse(_body(exc.status_code, exc.detail), status_code=exc.status_code, headers=getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, exc: RequestValidationError):
        fields = [{"field": ".".join(str(p) for p in e["loc"] if p != "body"), "message": e["msg"]} for e in exc.errors()]
        # `detail` stays the list FastAPI normally returns, so existing clients are unaffected.
        return JSONResponse(_body(422, exc.errors(), fields) | {"detail": [{k: v for k, v in e.items() if k in ("loc", "msg", "type")} for e in exc.errors()]}, status_code=422)
