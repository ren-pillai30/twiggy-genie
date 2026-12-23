from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from app.auth import decode_access_token
from app.tools import CORE_TOOLS, ToolRunner
from tests.conftest import Catalog, Headers, TokenFactory


async def place(
    client: AsyncClient, catalog: Catalog, headers: Headers, **body: Any
) -> tuple[int, dict[str, Any]]:
    dish = await catalog.dish(await catalog.restaurant())
    await client.post(
        "/api/cart/items",
        json={"dish_id": dish.external_id, "replace_cart": True},
        headers=headers,
    )
    preview = await client.post("/api/orders/preview", headers=headers)
    response = await client.post(
        "/api/orders",
        json={"confirmation_id": preview.json()["confirmation_id"], **body},
        headers=headers,
    )
    return response.status_code, response.json()


@pytest.mark.parametrize(
    ("sent", "stored"),
    [
        ("Leave at door", "Leave at door"),
        ("  Ring\r\n\tbell \u202e twice  ", "Ring bell twice"),
        ("x" * 200, "x" * 200),
        ("   ", None),
        (None, None),
    ],
)
async def test_instructions_are_cleaned_and_returned_everywhere(
    client: AsyncClient,
    catalog: Catalog,
    eval_user: TokenFactory,
    sent: str | None,
    stored: str | None,
) -> None:
    headers = await eval_user()
    status, order = await place(client, catalog, headers, delivery_instructions=sent)
    assert status == 201
    assert order["delivery_instructions"] == stored
    listed = (await client.get("/api/orders", headers=headers)).json()["orders"]
    assert [item["delivery_instructions"] for item in listed] == [stored]
    tracked = await client.get(f"/api/orders/{order['order_id']}", headers=headers)
    assert tracked.json()["delivery_instructions"] == stored
    cancelled = await client.post(f"/api/orders/{order['order_id']}/cancel", headers=headers)
    assert cancelled.json()["delivery_instructions"] == stored


async def test_instructions_are_optional(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    status, order = await place(client, catalog, await eval_user())
    assert (status, order["delivery_instructions"]) == (201, None)


@pytest.mark.parametrize("value", ["x" * 201, 7, ["door"], "nul\x00"])
async def test_invalid_instructions_do_not_place_an_order(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory, value: Any
) -> None:
    headers = await eval_user()
    status, _ = await place(client, catalog, headers, delivery_instructions=value)
    assert status == 422
    assert (await client.get("/api/orders", headers=headers)).json() == {"orders": []}
    assert (await client.get("/api/cart", headers=headers)).json()["item_count"] == 1


async def test_mcp_order_shape_is_unchanged(
    app: FastAPI, client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    headers = await eval_user()
    _, order = await place(client, catalog, headers, delivery_instructions="Ring bell")
    specs = {spec.name: spec for spec in CORE_TOOLS}
    assert "delivery_instructions" not in specs["place_order"].input_model.model_fields
    user_id = decode_access_token(headers["Authorization"].split()[1], app.state.settings)
    result = await ToolRunner(app.state.services).run(
        specs["track_order"], {"order_id": order["order_id"]}, user_id=user_id
    )
    assert result.ok
    assert set(result.model_dump(mode="json")["data"]) == set(
        specs["track_order"].output_model.model_fields
    )
