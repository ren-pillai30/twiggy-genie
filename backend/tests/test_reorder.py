import uuid
from decimal import Decimal
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import update

from app.models import Dish, Restaurant
from tests.conftest import Catalog, FrozenClock, Headers, TokenFactory


async def order_dishes(
    client: AsyncClient, headers: Headers, dishes: list[Dish], quantity: int = 1
) -> dict[str, Any]:
    for dish in dishes:
        added = await client.post(
            "/api/cart/items",
            json={"dish_id": dish.external_id, "quantity": quantity, "replace_cart": True},
            headers=headers,
        )
        assert added.status_code == 200, added.text
    preview = await client.post("/api/orders/preview", headers=headers)
    placed = await client.post(
        "/api/orders",
        json={"confirmation_id": preview.json()["confirmation_id"]},
        headers=headers,
    )
    assert placed.status_code == 201, placed.text
    body: dict[str, Any] = placed.json()
    return body


async def reorder(
    client: AsyncClient, headers: Headers, order_id: str, **body: Any
) -> tuple[int, dict[str, Any]]:
    response = await client.post(f"/api/orders/{order_id}/reorder", json=body, headers=headers)
    return response.status_code, response.json()


async def change_dish(app: FastAPI, dish: Dish, **values: Any) -> None:
    async with app.state.db.sessionmaker() as session:
        await session.execute(update(Dish).where(Dish.id == dish.id).values(**values))
        await session.commit()


async def cart_quantities(client: AsyncClient, headers: Headers) -> dict[str, int]:
    cart = (await client.get("/api/cart", headers=headers)).json()
    return {line["dish_id"]: line["quantity"] for line in cart["items"]}


async def test_reorder_restores_items_at_current_prices_without_doubling(
    app: FastAPI, client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    headers = await eval_user()
    kitchen = await catalog.restaurant()
    first, second = await catalog.dish(kitchen), await catalog.dish(kitchen)
    order = await order_dishes(client, headers, [first, second], quantity=2)
    await change_dish(app, first, price=Decimal("250.00"))
    for _ in range(2):
        status, body = await reorder(client, headers, order["order_id"])
        assert status == 200
        assert (body["added_count"], body["skipped"]) == (2, [])
        assert body["cart"]["subtotal"] == 900
    assert await cart_quantities(client, headers) == {first.external_id: 2, second.external_id: 2}


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"diet_type": "nonveg"}, "DIET_VIOLATION"),
        ({"allergens": ["groundnut"]}, "ALLERGEN_VIOLATION"),
        ({"is_available": False}, "DISH_UNAVAILABLE"),
    ],
)
async def test_reorder_skips_items_that_are_now_blocked(
    app: FastAPI,
    client: AsyncClient,
    catalog: Catalog,
    eval_user: TokenFactory,
    change: dict[str, Any],
    code: str,
) -> None:
    headers = await eval_user(diet="veg", allergens=["peanut"])
    kitchen = await catalog.restaurant()
    blocked, fine = await catalog.dish(kitchen), await catalog.dish(kitchen)
    order = await order_dishes(client, headers, [blocked, fine])
    await change_dish(app, blocked, **change)
    status, body = await reorder(client, headers, order["order_id"])
    assert status == 200
    assert body["added_count"] == 1
    assert [(item["dish_id"], item["code"]) for item in body["skipped"]] == [
        (blocked.external_id, code)
    ]
    assert await cart_quantities(client, headers) == {fine.external_id: 1}


async def test_reorder_follows_a_profile_change_and_keeps_the_cart_when_nothing_fits(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    headers = await eval_user()
    kitchen, other = await catalog.restaurant(), await catalog.restaurant()
    chicken = await catalog.dish(kitchen, diet_type="nonveg", name="Chicken Curry")
    rice = await catalog.dish(other)
    order = await order_dishes(client, headers, [chicken])
    await client.patch("/api/auth/me", json={"diet": "veg"}, headers=headers)
    await client.post("/api/cart/items", json={"dish_id": rice.external_id}, headers=headers)
    status, body = await reorder(client, headers, order["order_id"], replace_cart=True)
    assert status == 200
    assert body["added_count"] == 0
    assert body["skipped"][0]["code"] == "DIET_VIOLATION"
    assert await cart_quantities(client, headers) == {rice.external_id: 1}


async def test_reorder_is_rejected_while_the_restaurant_is_closed(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory, clock: FrozenClock
) -> None:
    headers = await eval_user()
    dish = await catalog.dish(await catalog.restaurant())
    order = await order_dishes(client, headers, [dish])
    clock.set_local(3)
    status, body = await reorder(client, headers, order["order_id"])
    assert (status, body["code"]) == (409, "RESTAURANT_CLOSED")
    assert body["details"]["hours"] == "09:00-23:00"
    assert await cart_quantities(client, headers) == {}


async def test_reorder_asks_before_replacing_another_cart(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    headers = await eval_user()
    dish = await catalog.dish(await catalog.restaurant())
    other = await catalog.dish(await catalog.restaurant())
    order = await order_dishes(client, headers, [dish])
    await client.post("/api/cart/items", json={"dish_id": other.external_id}, headers=headers)
    status, body = await reorder(client, headers, order["order_id"])
    assert (status, body["code"]) == (409, "RESTAURANT_CONFLICT")
    assert await cart_quantities(client, headers) == {other.external_id: 1}
    status, _ = await reorder(client, headers, order["order_id"], replace_cart=True)
    assert status == 200
    assert await cart_quantities(client, headers) == {dish.external_id: 1}


async def test_reorder_and_usuals_never_cross_users(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    alice, bob = await eval_user(), await eval_user()
    dish = await catalog.dish(await catalog.restaurant())
    order = await order_dishes(client, alice, [dish])
    assert (await reorder(client, bob, order["order_id"]))[0] == 404
    assert (await reorder(client, bob, str(uuid.uuid4())))[0] == 404
    assert (await client.get("/api/orders/usual", headers=bob)).json() == {"usuals": []}
    assert (await client.get("/api/orders/usual")).status_code == 401
    anonymous = await client.post(f"/api/orders/{order['order_id']}/reorder", json={})
    assert anonymous.status_code == 401


async def test_usuals_rank_by_frequency_and_use_the_latest_basket(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory, clock: FrozenClock
) -> None:
    headers = await eval_user()
    favourite, once = await catalog.restaurant(), await catalog.restaurant()
    old, new = await catalog.dish(favourite), await catalog.dish(favourite)
    single = await catalog.dish(once)
    placed = []
    for dish in (old, new, single):
        placed.append(await order_dishes(client, headers, [dish]))
        clock.advance(seconds=1)
    await client.post(f"/api/orders/{placed[2]['order_id']}/cancel", headers=headers)
    clock.advance(seconds=1)
    usuals = (await client.get("/api/orders/usual", headers=headers)).json()["usuals"]
    assert [(item["restaurant_id"], item["order_count"]) for item in usuals] == [
        (favourite.external_id, 2)
    ]
    assert usuals[0]["order_id"] == placed[1]["order_id"]
    assert [item["dish_id"] for item in usuals[0]["items"]] == [new.external_id]


async def test_usuals_follow_the_delivery_city(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    headers = await eval_user()
    kitchen: Restaurant = await catalog.restaurant()
    await order_dishes(client, headers, [await catalog.dish(kitchen)])
    await client.patch("/api/auth/me", json={"city": "Pune"}, headers=headers)
    assert (await client.get("/api/orders/usual", headers=headers)).json() == {"usuals": []}
