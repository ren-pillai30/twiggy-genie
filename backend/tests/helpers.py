from decimal import Decimal
from typing import Any

from httpx import AsyncClient

from tests.conftest import Catalog, Headers


async def place_order(
    client: AsyncClient, catalog: Catalog, headers: Headers, price: str = "300.00"
) -> dict[str, Any]:
    restaurant = await catalog.restaurant()
    dish = await catalog.dish(restaurant, price=Decimal(price))
    added = await client.post(
        "/api/cart/items", json={"dish_id": dish.external_id}, headers=headers
    )
    assert added.status_code == 200, added.text
    preview = await client.post("/api/orders/preview", headers=headers)
    assert preview.status_code == 200, preview.text
    placed = await client.post(
        "/api/orders",
        json={"confirmation_id": preview.json()["confirmation_id"]},
        headers=headers,
    )
    assert placed.status_code == 201, placed.text
    body: dict[str, Any] = placed.json()
    return body
