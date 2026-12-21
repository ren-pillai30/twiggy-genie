import logging
import re
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.errors import DomainError
from app.logging_config import request_id_var

logger = logging.getLogger("twiggy.http")

_REQUEST_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
}
HSTS_VALUE = "max-age=63072000; includeSubDomains"


def _request_id(request: Request) -> str:
    rid = getattr(request.state, "request_id", None)
    return rid if isinstance(rid, str) else request_id_var.get() or uuid.uuid4().hex


def _error(request: Request, status: int, payload: dict[str, object]) -> JSONResponse:
    rid = _request_id(request)
    return JSONResponse(
        status_code=status, content={**payload, "request_id": rid}, headers={"X-Request-ID": rid}
    )


def install_middleware(app: FastAPI, *, production: bool) -> None:
    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        incoming = request.headers.get("x-request-id", "")
        rid = incoming if _REQUEST_ID.match(incoming) else uuid.uuid4().hex
        request.state.request_id = rid
        token = request_id_var.set(rid)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        response.headers["X-Request-ID"] = rid
        for header, value in SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
        if production:
            response.headers.setdefault("Strict-Transport-Security", HSTS_VALUE)
        logger.info(
            "request",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                "user_id": getattr(request.state, "user_id", None),
            },
        )
        return response


def install_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def domain_error(request: Request, exc: DomainError) -> JSONResponse:
        return _error(request, exc.status_code, exc.to_payload())

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {"loc": [str(part) for part in error.get("loc", ())], "msg": str(error.get("msg", ""))}
            for error in exc.errors()
        ]
        return _error(
            request,
            422,
            {
                "ok": False,
                "code": "VALIDATION_ERROR",
                "message": "Invalid request.",
                "errors": errors,
            },
        )

    @app.exception_handler(RateLimitExceeded)
    async def rate_limited(request: Request, exc: RateLimitExceeded) -> JSONResponse:
        return _error(
            request, 429, {"ok": False, "code": "RATE_LIMITED", "message": "Too many requests."}
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        message = exc.detail if isinstance(exc.detail, str) else "Request failed."
        return _error(
            request, exc.status_code, {"ok": False, "code": "HTTP_ERROR", "message": message}
        )

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception) -> JSONResponse:
        logger.error("unhandled_error", exc_info=exc)
        return _error(
            request,
            500,
            {"ok": False, "code": "INTERNAL_ERROR", "message": "Internal server error."},
        )
