import pytest
from httpx import AsyncClient

from tests.conftest import Catalog, FrozenClock, TokenFactory
from tests.helpers import place_order


async def test_orders_are_listed_newest_first_with_bill_details(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory, clock: FrozenClock
) -> None:
    headers = await eval_user()
    placed = []
    for price in ("100.00", "200.00", "300.00"):
        placed.append(await place_order(client, catalog, headers, price))
        clock.advance(seconds=1)
    response = await client.get("/api/orders", headers=headers)
    assert response.status_code == 200
    orders = response.json()["orders"]
    assert [order["order_id"] for order in orders] == [
        order["order_id"] for order in reversed(placed)
    ]
    newest = orders[0]
    assert newest["restaurant_name"] == placed[-1]["restaurant_name"]
    assert newest["placed_at"] == placed[-1]["placed_at"]
    assert newest["delivery_address"] == placed[-1]["delivery_address"]
    assert newest["subtotal"] == newest["total_amount"] == 300
    line = newest["items"][0]
    assert (line["quantity"], line["unit_price"], line["line_total"]) == (1, 300, 300)
    assert "user_id" not in newest
    capped = await client.get("/api/orders", params={"limit": 2}, headers=headers)
    assert [order["order_id"] for order in capped.json()["orders"]] == [
        order["order_id"] for order in orders[:2]
    ]


async def test_orders_never_cross_users(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    alice, bob = await eval_user(), await eval_user()
    hers = await place_order(client, catalog, alice)
    his = await place_order(client, catalog, bob)
    alice_id = (await client.get("/api/auth/me", headers=alice)).json()["id"]
    listed = await client.get("/api/orders", params={"user_id": alice_id}, headers=bob)
    assert [order["order_id"] for order in listed.json()["orders"]] == [his["order_id"]]
    peek = await client.get(f"/api/orders/{hers['order_id']}", headers=bob)
    assert peek.status_code == 404


async def test_cancelled_orders_stay_listed(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    headers = await eval_user()
    order = await place_order(client, catalog, headers)
    await client.post(f"/api/orders/{order['order_id']}/cancel", headers=headers)
    listed = (await client.get("/api/orders", headers=headers)).json()["orders"]
    assert [(item["order_id"], item["status"]) for item in listed] == [
        (order["order_id"], "CANCELLED")
    ]


@pytest.mark.parametrize("limit", [0, 51])
async def test_order_list_is_bounded(
    client: AsyncClient, eval_user: TokenFactory, limit: int
) -> None:
    response = await client.get("/api/orders", params={"limit": limit}, headers=await eval_user())
    assert response.status_code == 422


async def test_order_list_requires_a_token(client: AsyncClient) -> None:
    assert (await client.get("/api/orders")).status_code == 401
