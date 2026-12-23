from decimal import Decimal
from typing import Any

from httpx import AsyncClient

from app.models import Dish, Restaurant
from tests.conftest import Catalog, FrozenClock, Headers, TokenFactory


async def fill_group(
    client: AsyncClient, host: Headers, restaurant: Restaurant, picks: list[tuple[str, Dish, int]]
) -> None:
    created = await client.post(
        "/api/group-orders", json={"restaurant_id": restaurant.external_id}, headers=host
    )
    group = created.json()
    for name, dish, quantity in picks:
        joined = await client.post(
            f"/api/public/group-orders/{group['share_code']}/items",
            json={"participant_name": name, "dish_id": dish.external_id, "quantity": quantity},
        )
        assert joined.status_code == 200, joined.text
    checkout = await client.post(f"/api/group-orders/{group['id']}/checkout", headers=host)
    assert checkout.status_code == 200, checkout.text


async def place(client: AsyncClient, headers: Headers) -> dict[str, Any]:
    preview = await client.post("/api/orders/preview", headers=headers)
    order = await client.post(
        "/api/orders",
        json={"confirmation_id": preview.json()["confirmation_id"]},
        headers=headers,
    )
    assert order.status_code == 201, order.text
    result: dict[str, Any] = order.json()
    return result


async def split(client: AsyncClient, headers: Headers, order: dict[str, Any]) -> dict[str, Any]:
    response = await client.get(f"/api/orders/{order['order_id']}/split", headers=headers)
    assert response.status_code == 200, response.text
    result: dict[str, Any] = response.json()
    return result


def owed(result: dict[str, Any]) -> dict[str, float]:
    totals: dict[str, float] = {}
    for line in result["lines"]:
        totals[line["participant_name"]] = (
            totals.get(line["participant_name"], 0) + line["line_total"]
        )
    return totals


async def test_split_adds_up_to_the_order_total(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory, clock: FrozenClock
) -> None:
    restaurant = await catalog.restaurant()
    dal = await catalog.dish(restaurant, price=Decimal("120.50"))
    rice = await catalog.dish(restaurant, price=Decimal("80.00"))
    host = await eval_user()
    await fill_group(
        client, host, restaurant, [("Asha", dal, 1), ("Ravi", rice, 2), ("Asha", rice, 1)]
    )
    clock.advance(seconds=5)
    order = await place(client, host)
    result = await split(client, host, order)
    assert owed(result) == {"Asha": 200.5, "Ravi": 160.0}
    assert result["unassigned_total"] == 0
    assert sum(owed(result).values()) == order["total_amount"]


async def test_split_follows_cart_edits_made_after_checkout(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory, clock: FrozenClock
) -> None:
    restaurant = await catalog.restaurant()
    dal = await catalog.dish(restaurant, price=Decimal(100))
    rice = await catalog.dish(restaurant, price=Decimal(50))
    host = await eval_user()
    await fill_group(client, host, restaurant, [("Asha", dal, 1), ("Ravi", dal, 1)])
    await client.patch(f"/api/cart/items/{dal.external_id}", json={"quantity": 1}, headers=host)
    await client.post("/api/cart/items", json={"dish_id": rice.external_id}, headers=host)
    clock.advance(seconds=5)
    result = await split(client, host, await place(client, host))
    assert owed(result) == {"Asha": 100.0}
    assert result["unassigned_total"] == 50.0


async def test_solo_orders_have_no_split_and_strangers_get_404(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory, clock: FrozenClock
) -> None:
    restaurant = await catalog.restaurant()
    dish = await catalog.dish(restaurant, price=Decimal(100))
    host, stranger = await eval_user(), await eval_user()
    await fill_group(client, host, restaurant, [("Asha", dish, 1)])
    clock.advance(seconds=5)
    group_order = await place(client, host)
    clock.advance(minutes=5)
    await client.post("/api/cart/items", json={"dish_id": dish.external_id}, headers=host)
    solo = await split(client, host, await place(client, host))
    assert solo == {"lines": [], "unassigned_total": 100.0}
    assert owed(await split(client, host, group_order)) == {"Asha": 100.0}
    hidden = await client.get(f"/api/orders/{group_order['order_id']}/split", headers=stranger)
    assert hidden.status_code == 404
