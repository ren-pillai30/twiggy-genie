import asyncio
import uuid
from typing import Any

import jwt
import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

from app.commerce import CommerceService
from app.config import ConfigurationError, get_settings
from app.db import Database
from app.logging_config import redact
from app.main import check_production
from tests.conftest import (
    TEST_ORIGIN,
    TEST_SECRET,
    Catalog,
    FrozenClock,
    TokenFactory,
    make_settings,
)
from tests.helpers import place_order
from tests.test_security import limited_client

ANONYMOUS_API = {
    ("POST", "/api/auth/signup"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/eval/token"),
    ("GET", "/api/public/group-orders/{share_code}"),
    ("GET", "/api/public/group-orders/{share_code}/menu"),
    ("POST", "/api/public/group-orders/{share_code}/items"),
}
POSTGRES = "postgresql+asyncpg://user:pw@db.example/twiggy"


def _api_routes(app: FastAPI) -> set[tuple[str, str]]:
    return {
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        for method in operations
        if path.startswith("/api/")
    }


@pytest.mark.parametrize("header", [None, "Basic abc", "Bearer not-a-token"])
async def test_every_private_route_rejects_missing_or_bad_auth(
    app: FastAPI, client: AsyncClient, header: str | None
) -> None:
    routes = _api_routes(app)
    assert routes >= ANONYMOUS_API
    private = routes - ANONYMOUS_API
    assert len(private) > 20
    headers = {"Authorization": header} if header else {}
    for method, template in sorted(private):
        path = template
        for name in ("order_id", "group_id", "session_id", "dish_id", "restaurant_id"):
            path = path.replace(f"{{{name}}}", str(uuid.uuid4()))
        response = await client.request(method, path, headers=headers)
        assert response.status_code == 401, (method, template)


async def test_every_order_route_hides_another_users_order(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    alice, bob = await eval_user(), await eval_user()
    order_id = (await place_order(client, catalog, alice))["order_id"]
    for method, suffix, body in (
        ("GET", "", None),
        ("GET", "/split", None),
        ("GET", "/events", None),
        ("POST", "/cancel", None),
        ("POST", "/reorder", {}),
    ):
        response = await client.request(
            method, f"/api/orders/{order_id}{suffix}", json=body, headers=bob
        )
        assert response.status_code == 404, suffix


async def test_favorites_and_profile_are_isolated(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    alice, bob = await eval_user(), await eval_user()
    url = f"/api/favorites/{(await catalog.restaurant()).external_id}"
    await client.post(url, headers=alice)
    await client.patch("/api/auth/me", json={"address": "12 Alice Road"}, headers=alice)
    assert (await client.delete(url, headers=bob)).status_code == 200
    assert (await client.get("/api/favorites", headers=bob)).json()["favorites"] == []
    assert len((await client.get("/api/favorites", headers=alice)).json()["favorites"]) == 1
    assert (await client.get("/api/auth/me", headers=bob)).json()["address"] is None


async def test_a_client_supplied_user_id_is_rejected(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    alice, bob = await eval_user(), await eval_user()
    alice_id = (await client.get("/api/auth/me", headers=alice)).json()["id"]
    dish = await catalog.dish(await catalog.restaurant())
    body = {"dish_id": dish.external_id, "user_id": alice_id}
    assert (await client.post("/api/cart/items", json=body, headers=bob)).status_code == 422
    forged = await client.patch("/api/auth/me", json={"user_id": alice_id}, headers=bob)
    assert forged.status_code == 422


@pytest.mark.parametrize(("algorithm", "key"), [("none", ""), ("HS512", TEST_SECRET * 2)])
async def test_unexpected_token_algorithms_are_rejected(
    client: AsyncClient, algorithm: str, key: str
) -> None:
    claims = {"sub": str(uuid.uuid4()), "iat": 1, "exp": 4102444800}
    token = jwt.encode(claims, key, algorithm=algorithm)
    response = await client.get("/api/cart", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


async def test_writes_have_a_tighter_limit_than_reads(clock: FrozenClock) -> None:
    async with limited_client(clock, rate_limit_api_write="2/minute") as client:
        token = (await client.post("/api/eval/token", json={"diet": "veg"})).json()["token"]
        headers = {"Authorization": f"Bearer {token}"}
        writes = [(await client.delete("/api/cart", headers=headers)).status_code for _ in range(3)]
        read = await client.get("/api/cart", headers=headers)
    assert writes == [200, 200, 429]
    assert read.status_code == 200


async def test_readiness_is_rate_limited(clock: FrozenClock) -> None:
    async with limited_client(clock, rate_limit_ready="1/minute") as client:
        statuses = [(await client.get("/ready")).status_code for _ in range(2)]
        live = await client.get("/health")
    assert statuses == [200, 429]
    assert live.status_code == 200


@pytest.mark.parametrize("hangs", [True, False])
async def test_database_outage_fails_readiness_but_not_liveness(
    app: FastAPI, client: AsyncClient, monkeypatch: pytest.MonkeyPatch, hangs: bool
) -> None:
    async def broken(self: CommerceService) -> None:
        if hangs:
            await asyncio.sleep(30)
        raise ConnectionRefusedError("db.internal refused")

    monkeypatch.setattr(CommerceService, "ready", broken)
    app.state.settings.readiness_timeout_seconds = 0.05
    ready = await client.get("/ready")
    assert ready.status_code == 503
    assert ready.json() == {"status": "degraded", "database": "error"}
    assert (await client.get("/health")).status_code == 200


@pytest.mark.parametrize(
    "failure",
    [
        OperationalError("SELECT secret", {}, Exception("db.internal")),
        PoolTimeoutError("QueuePool limit"),
        TimeoutError(),
        ConnectionRefusedError("db.internal"),
    ],
)
async def test_database_outage_returns_a_clean_503(
    client: AsyncClient,
    eval_user: TokenFactory,
    monkeypatch: pytest.MonkeyPatch,
    failure: Exception,
) -> None:
    headers = await eval_user()

    async def broken(self: CommerceService) -> None:
        raise failure

    monkeypatch.setattr(CommerceService, "view_cart", broken)
    response = await client.get("/api/cart", headers=headers)
    assert (response.status_code, response.json()["code"]) == (503, "SERVICE_UNAVAILABLE")
    assert response.headers["Retry-After"]
    assert response.json()["request_id"]
    assert "secret" not in response.text
    assert "db.internal" not in response.text


async def test_cors_does_not_allow_credentials(client: AsyncClient) -> None:
    response = await client.get("/health", headers={"Origin": TEST_ORIGIN})
    assert response.headers["access-control-allow-origin"] == TEST_ORIGIN
    assert "access-control-allow-credentials" not in response.headers


@pytest.mark.parametrize("secret", ["replace-with-at-least-32-random-bytes", "ab" * 20])
def test_placeholder_secrets_are_rejected(secret: str) -> None:
    with pytest.raises(ValidationError):
        make_settings(jwt_secret=secret)


def test_startup_errors_name_the_variable_without_its_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", POSTGRES)
    monkeypatch.setenv("JWT_SECRET", "short-private-value")
    get_settings.cache_clear()
    try:
        with pytest.raises(ConfigurationError) as caught:
            get_settings()
    finally:
        get_settings.cache_clear()
    assert "JWT_SECRET" in str(caught.value)
    assert "short-private-value" not in str(caught.value)


def test_production_refuses_unsafe_configuration() -> None:
    with pytest.raises(ConfigurationError, match=r"DATABASE_URL.*ALLOWED_ORIGINS"):
        check_production(make_settings(environment="production", allowed_origins=[]))
    check_production(make_settings(environment="production", database_url=POSTGRES))
    check_production(make_settings(allowed_origins=[]))


async def test_postgres_engine_has_bounded_waits(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    def capture(url: Any, **options: Any) -> Any:
        captured.update(options)
        raise InterruptedError

    monkeypatch.setattr("app.db.create_async_engine", capture)
    with pytest.raises(InterruptedError):
        Database(make_settings(database_url=POSTGRES), command_timeout=7)
    assert captured["pool_pre_ping"] is True
    assert captured["pool_timeout"] == 10
    assert captured["connect_args"] == {"timeout": 10, "command_timeout": 7}


def test_logs_redact_connection_strings_and_api_keys() -> None:
    key = "AIza" + "x" * 30
    cleaned = redact(f"{POSTGRES} failed with {key}")
    assert "user:pw" not in cleaned
    assert key not in cleaned
