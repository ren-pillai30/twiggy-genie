import asyncio
import logging
import re
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.errors import DomainError, ServiceUnavailable
from app.logging_config import request_id_var

logger = logging.getLogger("twiggy.http")

_REQUEST_ID = re.compile(r"[A-Za-z0-9-]{8,64}")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
PRODUCTION_HEADERS = {
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "Content-Security-Policy": "default-src 'none'; base-uri 'none'; frame-ancestors 'none'",
}
MAX_LOGGED_PATH = 200
RETRY_AFTER_SECONDS = "5"
UNCACHED_PREFIXES = ("/api/", "/mcp")


def _request_id(request: Request) -> str:
    rid = getattr(request.state, "request_id", None)
    return rid if isinstance(rid, str) else request_id_var.get() or uuid.uuid4().hex


def _error(request: Request, status: int, payload: dict[str, object]) -> JSONResponse:
    rid = _request_id(request)
    return JSONResponse(
        status_code=status, content={**payload, "request_id": rid}, headers={"X-Request-ID": rid}
    )


def _internal_error(request: Request, exc: Exception) -> JSONResponse:
    logger.error("unhandled_error", exc_info=exc)
    return _error(
        request,
        500,
        {"ok": False, "code": "INTERNAL_ERROR", "message": "Internal server error."},
    )


async def _dependency_failure(request: Request, exc: Exception) -> JSONResponse:
    if isinstance(exc, DBAPIError) and not (
        isinstance(exc, OperationalError | InterfaceError) or exc.connection_invalidated
    ):
        return _internal_error(request, exc)
    logger.error("dependency_unavailable", exc_info=exc)
    unavailable = ServiceUnavailable()
    response = _error(request, unavailable.status_code, unavailable.to_payload())
    response.headers["Retry-After"] = RETRY_AFTER_SECONDS
    return response


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp, *, production: bool) -> None:
        self.app = app
        self.headers = {**SECURITY_HEADERS, **(PRODUCTION_HEADERS if production else {})}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_secured(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in self.headers.items():
                    headers.setdefault(name, value)
                if scope["path"].startswith(UNCACHED_PREFIXES):
                    headers.setdefault("Cache-Control", "no-store")
            await send(message)

        await self.app(scope, receive, send_secured)


class BodyLimitMiddleware:
    def __init__(self, app: ASGIApp, *, max_bytes: int, timeout_seconds: float) -> None:
        self.app = app
        self.max_bytes = max_bytes
        self.timeout_seconds = timeout_seconds

    async def _read(self, request: Request, receive: Receive) -> Message | None:
        declared = request.headers.get("content-length", "")
        if declared.isdecimal() and int(declared) > self.max_bytes:
            return None
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] != "http.request":
                return message
            body += message.get("body", b"")
            if len(body) > self.max_bytes:
                return None
            if not message.get("more_body", False):
                return {"type": "http.request", "body": bytes(body), "more_body": False}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        try:
            async with asyncio.timeout(self.timeout_seconds):
                buffered = await self._read(request, receive)
        except TimeoutError:
            payload = {"ok": False, "code": "REQUEST_TIMEOUT", "message": "The upload timed out."}
            await _error(request, 408, payload)(scope, receive, send)
            return
        if buffered is None:
            payload = {
                "ok": False,
                "code": "PAYLOAD_TOO_LARGE",
                "message": "The request body is too large.",
            }
            await _error(request, 413, payload)(scope, receive, send)
            return
        pending: list[Message] = [buffered]

        async def replay() -> Message:
            return pending.pop() if pending else await receive()

        await self.app(scope, replay, send)


def _logged_path(scope: Scope) -> str:
    template = getattr(scope.get("route"), "path", None)
    path = template if isinstance(template, str) else str(scope["path"])
    return path[:MAX_LOGGED_PATH]


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        incoming = request.headers.get("x-request-id", "")
        rid = incoming if _REQUEST_ID.fullmatch(incoming) else uuid.uuid4().hex
        request.state.request_id = rid
        token = request_id_var.set(rid)
        started = time.perf_counter()
        status: int | None = None

        async def send_tagged(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = rid
            await send(message)

        try:
            await self.app(scope, receive, send_tagged)
        except Exception as exc:
            if status is not None:
                raise
            await _internal_error(request, exc)(scope, receive, send_tagged)
        finally:
            logger.info(
                "request",
                extra={
                    "method": request.method,
                    "path": _logged_path(scope),
                    "status": status,
                    "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                },
            )
            request_id_var.reset(token)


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

    for failure in (DBAPIError, PoolTimeoutError, TimeoutError, ConnectionError):
        app.add_exception_handler(failure, _dependency_failure)

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception) -> JSONResponse:
        return _internal_error(request, exc)
