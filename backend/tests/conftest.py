import asyncio
import itertools
import os
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.main import create_app
from app.models import Base, Dish, Restaurant

TEST_SECRET = "pytest-only-secret-0123456789abcdefghijklmnop"
TEST_ORIGIN = "http://localhost:5173"
TEST_CITY = "Bengaluru"
POSTGRES_URL = os.environ.get("TEST_POSTGRES_URL")
START = datetime(2026, 1, 15, 7, 30, tzinfo=UTC)

Headers = dict[str, str]
TokenFactory = Callable[..., Awaitable[Headers]]


class FrozenClock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta: float) -> None:
        self.now += timedelta(**delta)

    def set_local(self, hour: int, minute: int = 0) -> None:
        local_zone = make_settings().local_timezone
        local = self.now.astimezone(local_zone).replace(hour=hour, minute=minute)
        self.now = local.astimezone(UTC)


def make_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "environment": "test",
        "database_url": "sqlite+aiosqlite://",
        "jwt_secret": TEST_SECRET,
        "allowed_origins": [TEST_ORIGIN],
        "rate_limit_enabled": False,
        "order_sim_step_seconds": 10,
        "confirmation_ttl_seconds": 300,
        "data_dir": "nonexistent-test-data-dir",
        "mcp_allowed_hosts": ["test"],
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


class Catalog:
    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        self.sessionmaker = sessionmaker
        self.counter = itertools.count(1)

    async def _save(self, row: Restaurant | Dish) -> None:
        async with self.sessionmaker() as session:
            session.add(row)
            await session.commit()

    async def restaurant(self, **overrides: Any) -> Restaurant:
        number = next(self.counter)
        values: dict[str, Any] = {
            "external_id": f"R-{uuid.uuid4().hex[:12]}",
            "name": f"Kitchen {number}",
            "city": TEST_CITY,
            "lat": 12.9716,
            "lng": 77.5946,
            "cuisines": ["north indian"],
            "rating": 4.2,
            "is_open": True,
            "open_time": time(9, 0),
            "close_time": time(23, 0),
            "avg_prep_time_min": 15,
        }
        values.update(overrides)
        restaurant = Restaurant(**values)
        await self._save(restaurant)
        return restaurant

    async def dish(self, restaurant: Restaurant, **overrides: Any) -> Dish:
        number = next(self.counter)
        values: dict[str, Any] = {
            "external_id": f"D-{uuid.uuid4().hex[:12]}",
            "restaurant_id": restaurant.id,
            "name": f"Plain Rice {number}",
            "price": Decimal("200.00"),
            "diet_type": "veg",
            "is_jain": False,
            "allergens": [],
            "is_available": True,
        }
        values.update(overrides)
        dish = Dish(**values)
        await self._save(dish)
        return dish


@asynccontextmanager
async def running(application: FastAPI) -> AsyncIterator[FastAPI]:
    started = asyncio.Event()
    stop = asyncio.Event()

    async def hold() -> None:
        async with application.router.lifespan_context(application):
            started.set()
            await stop.wait()

    task = asyncio.create_task(hold())
    await started.wait()
    try:
        yield application
    finally:
        stop.set()
        await task


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(START)


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
async def app(settings: Settings, clock: FrozenClock) -> AsyncIterator[FastAPI]:
    application = create_app(settings, clock)
    async with running(application):
        async with application.state.db.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        yield application


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


@pytest.fixture
def catalog(app: FastAPI) -> Catalog:
    return Catalog(app.state.db.sessionmaker)


@pytest.fixture
def eval_user(client: AsyncClient) -> TokenFactory:
    async def factory(**body: Any) -> Headers:
        payload: dict[str, Any] = {"diet": "nonveg", "allergens": [], "city": TEST_CITY}
        payload.update(body)
        response = await client.post("/api/eval/token", json=payload)
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['token']}"}

    return factory


@pytest.fixture(
    params=[
        "sqlite",
        pytest.param(
            "postgres",
            marks=pytest.mark.skipif(not POSTGRES_URL, reason="TEST_POSTGRES_URL is not set"),
        ),
    ]
)
async def shop(
    request: pytest.FixtureRequest, tmp_path: Path, clock: FrozenClock
) -> AsyncIterator[FastAPI]:
    url = POSTGRES_URL if request.param == "postgres" else f"sqlite+aiosqlite:///{tmp_path}/shop.db"
    application = create_app(make_settings(database_url=url), clock)
    async with running(application):
        async with application.state.db.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        yield application


@pytest.fixture
async def http(shop: FastAPI) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=shop, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
