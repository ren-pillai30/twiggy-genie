import uuid
from decimal import Decimal

from httpx import AsyncClient

from tests.conftest import Catalog, TokenFactory
from tests.helpers import place_order


async def test_other_user_cannot_read_or_cancel_order(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    alice = await eval_user()
    bob = await eval_user()
    order = await place_order(client, catalog, alice)
    order_id = order["order_id"]
    assert (await client.get(f"/api/orders/{order_id}", headers=alice)).status_code == 200
    peek = await client.get(f"/api/orders/{order_id}", headers=bob)
    cancel = await client.post(f"/api/orders/{order_id}/cancel", headers=bob)
    assert peek.status_code == 404
    assert cancel.status_code == 404
    assert (await client.get("/api/orders", headers=bob)).json()["orders"] == []
    assert (await client.get(f"/api/orders/{order_id}", headers=alice)).json()["status"] != (
        "CANCELLED"
    )


async def test_other_user_cannot_use_confirmation(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    alice = await eval_user()
    bob = await eval_user()
    restaurant = await catalog.restaurant()
    dish = await catalog.dish(restaurant, price=Decimal("120.00"))
    for headers in (alice, bob):
        await client.post("/api/cart/items", json={"dish_id": dish.external_id}, headers=headers)
    preview = await client.post("/api/orders/preview", headers=alice)
    stolen = await client.post(
        "/api/orders", json={"confirmation_id": preview.json()["confirmation_id"]}, headers=bob
    )
    assert stolen.status_code == 404
    assert stolen.json()["code"] == "CONFIRMATION_NOT_FOUND"


async def test_carts_are_isolated(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    alice = await eval_user()
    bob = await eval_user()
    restaurant = await catalog.restaurant()
    dish = await catalog.dish(restaurant)
    await client.post("/api/cart/items", json={"dish_id": dish.external_id}, headers=alice)
    assert (await client.get("/api/cart", headers=bob)).json()["items"] == []
    removal = await client.delete(f"/api/cart/items/{dish.external_id}", headers=bob)
    assert removal.status_code == 404
    assert len((await client.get("/api/cart", headers=alice)).json()["items"]) == 1


async def test_unknown_order_is_404(client: AsyncClient, eval_user: TokenFactory) -> None:
    headers = await eval_user()
    response = await client.get(f"/api/orders/{uuid.uuid4()}", headers=headers)
    assert response.status_code == 404
