from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.models import Base
from tests.conftest import TEST_ORIGIN, FrozenClock, make_settings


async def test_health_is_live_and_ready_checks_the_database(client: AsyncClient) -> None:
    live = await client.get("/health")
    ready = await client.get("/ready")
    assert (live.status_code, live.json()) == (200, {"status": "ok"})
    assert (ready.status_code, ready.json()) == (200, {"status": "ok", "database": "ok"})


async def test_security_headers_and_request_id(client: AsyncClient) -> None:
    response = await client.get("/health", headers={"X-Request-ID": "client-supplied-123"})
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert response.headers["X-Request-ID"] == "client-supplied-123"
    assert "Strict-Transport-Security" not in response.headers
    spoofed = await client.get("/health", headers={"X-Request-ID": "bad id\nwith newline"})
    assert spoofed.headers["X-Request-ID"] != "bad id\nwith newline"


async def test_hsts_in_production(clock: FrozenClock) -> None:
    app = create_app(make_settings(environment="production"), clock)
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        response = await http.get("/health")
        docs = await http.get("/docs")
    await app.state.db.dispose()
    assert response.status_code == 200
    assert "max-age" in response.headers["Strict-Transport-Security"]
    assert docs.status_code == 404


async def test_unhandled_errors_hide_internals(app: FastAPI, client: AsyncClient) -> None:
    async def explode() -> None:
        raise RuntimeError("SELECT secret FROM internals")

    app.add_api_route("/boom", explode)
    response = await client.get("/boom")
    assert response.status_code == 500
    body = response.json()
    assert body["code"] == "INTERNAL_ERROR"
    assert body["request_id"]
    assert "SELECT" not in response.text
    assert "Traceback" not in response.text


async def test_validation_errors_do_not_echo_input(client: AsyncClient) -> None:
    response = await client.post(
        "/api/auth/login", json={"email": "not-an-email", "password": "hunter2-secret"}
    )
    assert response.status_code == 422
    assert "hunter2-secret" not in response.text
    assert response.json()["code"] == "VALIDATION_ERROR"


async def test_cors_allows_only_configured_origin(client: AsyncClient) -> None:
    allowed = await client.options(
        "/api/cart",
        headers={"Origin": TEST_ORIGIN, "Access-Control-Request-Method": "GET"},
    )
    denied = await client.options(
        "/api/cart",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert allowed.headers["access-control-allow-origin"] == TEST_ORIGIN
    assert "access-control-allow-origin" not in denied.headers


async def test_rate_limit_applies_to_eval_token(clock: FrozenClock) -> None:
    app = create_app(make_settings(rate_limit_enabled=True, rate_limit_eval="2/minute"), clock)
    async with app.state.db.engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        statuses = [
            (await http.post("/api/eval/token", json={"diet": "veg"})).status_code for _ in range(3)
        ]
    app.state.limiter.reset()
    await app.state.db.dispose()
    assert statuses == [200, 200, 429]
