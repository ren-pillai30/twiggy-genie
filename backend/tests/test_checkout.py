import uuid
from decimal import Decimal
from typing import Any

from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select

from app.models import Dish, Restaurant
from tests.conftest import Catalog, FrozenClock, TokenFactory

Headers = dict[str, str]


async def _cart_with(
    client: AsyncClient, catalog: Catalog, headers: Headers, price: str = "250.00", qty: int = 2
) -> tuple[Restaurant, str]:
    restaurant = await catalog.restaurant()
    dish = await catalog.dish(restaurant, price=Decimal(price))
    response = await client.post(
        "/api/cart/items", json={"dish_id": dish.external_id, "quantity": qty}, headers=headers
    )
    assert response.status_code == 200, response.text
    return restaurant, dish.external_id


async def _preview(client: AsyncClient, headers: Headers) -> dict[str, Any]:
    response = await client.post("/api/orders/preview", headers=headers)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def _place(client: AsyncClient, headers: Headers, confirmation_id: str, **extra: Any) -> Any:
    return await client.post(
        "/api/orders", json={"confirmation_id": confirmation_id, **extra}, headers=headers
    )


async def test_preview_then_place_happy_path(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    headers = await eval_user()
    restaurant, _ = await _cart_with(client, catalog, headers)
    preview = await _preview(client, headers)
    assert preview["total_amount"] == 500.0
    assert preview["requires_high_value_ack"] is False
    assert preview["warning"] is None
    assert preview["eta_minutes"] == (restaurant.avg_prep_time_min or 0) + 8
    placed = await _place(client, headers, preview["confirmation_id"])
    assert placed.status_code == 201
    order = placed.json()
    assert order["status"] == "PLACED"
    assert order["total_amount"] == 500.0
    assert order["status_history"][0]["status"] == "PLACED"
    cart = await client.get("/api/cart", headers=headers)
    assert cart.json()["items"] == []


async def test_place_without_preview_is_rejected(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    headers = await eval_user()
    await _cart_with(client, catalog, headers)
    response = await _place(client, headers, str(uuid.uuid4()))
    assert response.status_code == 404
    assert response.json()["code"] == "CONFIRMATION_NOT_FOUND"
    malformed = await _place(client, headers, "not-a-uuid")
    assert malformed.status_code == 422


async def test_confirmation_cannot_be_reused(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    headers = await eval_user()
    _, dish_id = await _cart_with(client, catalog, headers)
    preview = await _preview(client, headers)
    assert (await _place(client, headers, preview["confirmation_id"])).status_code == 201
    await client.post("/api/cart/items", json={"dish_id": dish_id}, headers=headers)
    reused = await _place(client, headers, preview["confirmation_id"])
    assert reused.status_code == 409
    assert reused.json()["code"] == "CONFIRMATION_USED"


async def test_expired_confirmation_is_rejected(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory, clock: FrozenClock
) -> None:
    headers = await eval_user()
    await _cart_with(client, catalog, headers)
    preview = await _preview(client, headers)
    clock.advance(seconds=301)
    response = await _place(client, headers, preview["confirmation_id"])
    assert response.status_code == 409
    assert response.json()["code"] == "CONFIRMATION_EXPIRED"


async def test_cart_tampering_after_preview_is_rejected(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    headers = await eval_user()
    _, dish_id = await _cart_with(client, catalog, headers)
    preview = await _preview(client, headers)
    await client.patch(f"/api/cart/items/{dish_id}", json={"quantity": 9}, headers=headers)
    response = await _place(client, headers, preview["confirmation_id"])
    assert response.status_code == 409
    assert response.json()["code"] == "CART_CHANGED"


async def test_emptied_cart_after_preview_is_rejected(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    headers = await eval_user()
    await _cart_with(client, catalog, headers)
    preview = await _preview(client, headers)
    await client.delete("/api/cart", headers=headers)
    response = await _place(client, headers, preview["confirmation_id"])
    assert response.json()["code"] == "CART_CHANGED"


async def test_high_value_requires_explicit_ack(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    headers = await eval_user()
    await _cart_with(client, catalog, headers, price="700.00", qty=3)
    preview = await _preview(client, headers)
    assert preview["total_amount"] == 2100.0
    assert preview["requires_high_value_ack"] is True
    assert preview["warning"]
    rejected = await _place(client, headers, preview["confirmation_id"])
    assert rejected.status_code == 400
    assert rejected.json()["code"] == "HIGH_VALUE_ACK_REQUIRED"
    still_valid = await _place(client, headers, preview["confirmation_id"], confirm_high_value=True)
    assert still_valid.status_code == 201


async def test_exactly_threshold_does_not_need_ack(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    headers = await eval_user()
    await _cart_with(client, catalog, headers, price="1000.00", qty=2)
    preview = await _preview(client, headers)
    assert preview["requires_high_value_ack"] is False
    assert (await _place(client, headers, preview["confirmation_id"])).status_code == 201


async def test_restaurant_closing_after_preview_blocks_place(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory, clock: FrozenClock
) -> None:
    headers = await eval_user()
    await _cart_with(client, catalog, headers)
    clock.set_local(22, 58)
    preview = await _preview(client, headers)
    clock.set_local(23, 1)
    response = await _place(client, headers, preview["confirmation_id"])
    assert response.status_code == 409
    assert response.json()["code"] == "RESTAURANT_CLOSED"


async def test_preview_requires_items(client: AsyncClient, eval_user: TokenFactory) -> None:
    headers = await eval_user()
    response = await client.post("/api/orders/preview", headers=headers)
    assert response.json()["code"] == "CART_EMPTY"


async def test_idempotency_key_replays_same_order(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    headers = await eval_user()
    await _cart_with(client, catalog, headers)
    preview = await _preview(client, headers)
    keyed = {**headers, "Idempotency-Key": "order-key-0001"}
    first = await _place(client, keyed, preview["confirmation_id"])
    second = await _place(client, keyed, preview["confirmation_id"])
    assert first.status_code == second.status_code == 201
    assert first.json()["order_id"] == second.json()["order_id"]
    other = await _place(client, keyed, str(uuid.uuid4()))
    assert other.json()["code"] == "IDEMPOTENCY_CONFLICT"
    orders = await client.get("/api/orders", headers=headers)
    assert len(orders.json()["orders"]) == 1


async def test_guardrails_rechecked_at_checkout(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory, app: FastAPI
) -> None:
    headers = await eval_user(diet="veg")
    _, dish_id = await _cart_with(client, catalog, headers)
    preview = await _preview(client, headers)
    async with app.state.db.sessionmaker() as session:
        dish = await session.scalar(select(Dish).where(Dish.external_id == dish_id))
        assert dish is not None
        dish.diet_type = "nonveg"
        await session.commit()
    response = await _place(client, headers, preview["confirmation_id"])
    assert response.json()["code"] == "DIET_VIOLATION"
