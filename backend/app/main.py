import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.routing import Route

from app import rate_limit
from app.commerce import Clock
from app.config import MIN_JWT_SECRET_BYTES, ConfigurationError, Settings, get_settings
from app.db import Database
from app.llm_providers import build_providers
from app.logging_config import configure_logging
from app.mcp_server import MCPGateway
from app.middleware import (
    BodyLimitMiddleware,
    RequestContextMiddleware,
    SecurityHeadersMiddleware,
    install_exception_handlers,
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

logger = logging.getLogger("twiggy.startup")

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
    providers = build_providers(resolved)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        _assert_secure(app.state.settings)
        try:
            async with app.state.mcp.session_manager.run():
                yield
        finally:
            for provider in providers:
                await provider.close()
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
    app.state.db = Database(resolved, command_timeout=resolved.db_command_timeout_seconds)
    app.state.clock = clock
    app.state.services = service_factory(app.state.db, resolved, clock)
    app.state.mcp = MCPGateway(resolved, app.state.services)
    app.state.llm = providers[0] if providers else None
    app.state.llm_fallbacks = providers[1:]
    app.state.weather = WeatherClient(resolved)
    rate_limit.configure(resolved)
    app.state.limiter = rate_limit.limiter

    install_exception_handlers(app)
    app.add_middleware(
        BodyLimitMiddleware,
        max_bytes=resolved.max_request_body_bytes,
        timeout_seconds=resolved.request_body_timeout_seconds,
    )
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.allowed_origins,
        allow_credentials=False,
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


def check_production(settings: Settings) -> None:
    if not settings.is_production:
        return
    for warning in settings.production_warnings():
        logger.warning("configuration_warning: %s", warning)
    problems = settings.production_errors()
    if problems:
        raise ConfigurationError(f"Invalid production configuration. {'; '.join(problems)}")


def build_app() -> FastAPI:
    configure_logging()
    settings = get_settings()
    check_production(settings)
    return create_app(settings)
