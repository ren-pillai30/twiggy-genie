import asyncio
import os
import uuid
from collections import Counter
from collections.abc import AsyncIterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.main import create_app
from app.models import Base, Order
from tests.conftest import TEST_CITY, Catalog, FrozenClock, Headers, make_settings, running

POSTGRES_URL = os.environ.get("TEST_POSTGRES_URL")
ATTEMPTS = 6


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


async def _shopper(shop: FastAPI, http: AsyncClient) -> Headers:
    catalog = Catalog(shop.state.db.sessionmaker)
    dish = await catalog.dish(await catalog.restaurant(), price=Decimal("150.00"))
    token = await http.post("/api/eval/token", json={"diet": "nonveg", "city": TEST_CITY})
    headers = {"Authorization": f"Bearer {token.json()['token']}"}
    added = await http.post("/api/cart/items", json={"dish_id": dish.external_id}, headers=headers)
    assert added.status_code == 200, added.text
    return headers


async def _preview(http: AsyncClient, headers: Headers) -> str:
    response = await http.post("/api/orders/preview", headers=headers)
    assert response.status_code == 200, response.text
    return str(response.json()["confirmation_id"])


async def _submit(http: AsyncClient, headers: Headers, confirmation_ids: list[str]) -> list[Any]:
    await asyncio.gather(*(http.get("/api/cart", headers=headers) for _ in confirmation_ids))
    return await asyncio.gather(
        *(
            http.post("/api/orders", json={"confirmation_id": item}, headers=headers)
            for item in confirmation_ids
        )
    )


async def _order_total(shop: FastAPI, orders: list[Any]) -> int:
    ids = {uuid.UUID(item["confirmation_id"]) for item in orders}
    async with shop.state.db.sessionmaker() as session:
        count = await session.scalar(
            select(func.count()).select_from(Order).where(Order.confirmation_id.in_(ids))
        )
    return int(count or 0)


def _codes(responses: list[Any]) -> Counter[str]:
    return Counter(
        "PLACED" if response.status_code == 201 else response.json()["code"]
        for response in responses
    )


async def test_concurrent_double_submit_places_one_order(shop: FastAPI, http: AsyncClient) -> None:
    headers = await _shopper(shop, http)
    confirmation = await _preview(http, headers)
    responses = await _submit(http, headers, [confirmation] * ATTEMPTS)
    assert _codes(responses) == {"PLACED": 1, "CONFIRMATION_USED": ATTEMPTS - 1}
    assert await _order_total(shop, [{"confirmation_id": confirmation}]) == 1


async def test_two_previews_of_one_cart_cannot_both_be_placed(
    shop: FastAPI, http: AsyncClient
) -> None:
    headers = await _shopper(shop, http)
    confirmations = [await _preview(http, headers) for _ in range(ATTEMPTS)]
    responses = await _submit(http, headers, confirmations)
    assert _codes(responses) == {"PLACED": 1, "CART_CHANGED": ATTEMPTS - 1}
    assert await _order_total(shop, [{"confirmation_id": item} for item in confirmations]) == 1


async def test_concurrent_retries_with_one_key_return_the_same_order(
    shop: FastAPI, http: AsyncClient
) -> None:
    headers = await _shopper(shop, http)
    confirmation = await _preview(http, headers)
    keyed = {**headers, "Idempotency-Key": f"retry-{uuid.uuid4().hex}"}
    responses = await _submit(http, keyed, [confirmation] * ATTEMPTS)
    assert _codes(responses) == {"PLACED": ATTEMPTS}
    assert len({response.json()["order_id"] for response in responses}) == 1


async def test_one_key_cannot_be_raced_across_two_confirmations(
    shop: FastAPI, http: AsyncClient
) -> None:
    headers = await _shopper(shop, http)
    confirmations = [await _preview(http, headers) for _ in range(2)]
    keyed = {**headers, "Idempotency-Key": f"shared-{uuid.uuid4().hex}"}
    responses = await _submit(http, keyed, confirmations)
    assert _codes(responses) == {"PLACED": 1, "IDEMPOTENCY_CONFLICT": 1}
