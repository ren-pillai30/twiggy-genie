from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.routing import Route

from app import rate_limit
from app.commerce import Clock
from app.config import MIN_JWT_SECRET_BYTES, Settings, get_settings
from app.db import Database
from app.llm import GeminiClient
from app.logging_config import configure_logging
from app.mcp_server import MCPGateway
from app.middleware import (
    BodyLimitMiddleware,
    SecurityHeadersMiddleware,
    install_exception_handlers,
    install_middleware,
)
from app.models import utcnow
from app.routers import (
    auth,
    cart,
    chat_router,
    combos,
    eval_token,
    favorites,
    group_orders,
    health,
    orders,
    restaurants,
    weather,
)
from app.tools import service_factory
from app.weather import WeatherClient

ALLOWED_METHODS = ["GET", "POST", "PATCH", "DELETE", "OPTIONS"]
ALLOWED_HEADERS = [
    "Authorization",
    "Content-Type",
    "Idempotency-Key",
    "X-Request-ID",
    "Mcp-Session-Id",
    "Mcp-Protocol-Version",
]
MCP_METHODS = ["GET", "POST", "DELETE"]


def _assert_secure(settings: Settings) -> None:
    if len(settings.jwt_secret.get_secret_value().encode()) < MIN_JWT_SECRET_BYTES:
        raise RuntimeError("JWT_SECRET is too short")
    if "*" in settings.allowed_origins:
        raise RuntimeError("ALLOWED_ORIGINS must not contain a wildcard")


def create_app(settings: Settings | None = None, clock: Clock = utcnow) -> FastAPI:
    resolved = settings or get_settings()
    _assert_secure(resolved)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        _assert_secure(app.state.settings)
        async with app.state.mcp.session_manager.run():
            yield
        await app.state.weather.close()
        await app.state.db.dispose()

    app = FastAPI(
        title="Twiggy Commerce API",
        lifespan=lifespan,
        docs_url=None if resolved.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if resolved.is_production else "/openapi.json",
    )
    app.state.settings = resolved
    app.state.db = Database(resolved)
    app.state.clock = clock
    app.state.services = service_factory(app.state.db, resolved, clock)
    app.state.mcp = MCPGateway(resolved, app.state.services)
    app.state.llm = GeminiClient(resolved) if resolved.llm_configured else None
    app.state.weather = WeatherClient(resolved)
    rate_limit.configure(resolved)
    app.state.limiter = rate_limit.limiter

    install_exception_handlers(app)
    app.add_middleware(
        BodyLimitMiddleware,
        max_bytes=resolved.max_request_body_bytes,
        timeout_seconds=resolved.request_body_timeout_seconds,
    )
    install_middleware(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.allowed_origins,
        allow_credentials=True,
        allow_methods=ALLOWED_METHODS,
        allow_headers=ALLOWED_HEADERS,
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(SecurityHeadersMiddleware, production=resolved.is_production)

    for router in (
        health.router,
        auth.router,
        eval_token.router,
        restaurants.router,
        cart.router,
        chat_router.router,
        orders.router,
        group_orders.router,
        group_orders.public_router,
        weather.router,
        favorites.router,
        combos.router,
    ):
        app.include_router(router)
    app.router.routes.append(Route("/mcp", endpoint=app.state.mcp, methods=MCP_METHODS))
    return app


def build_app() -> FastAPI:
    configure_logging()
    return create_app()
