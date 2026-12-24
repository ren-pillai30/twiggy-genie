import asyncio
from collections import Counter
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from app.commerce import CommerceService
from app.models import Order
from tests.conftest import TEST_CITY, Catalog, FrozenClock, Headers
from tests.helpers import place_order

ATTEMPTS = 6


async def _guest(http: AsyncClient) -> Headers:
    token = await http.post("/api/eval/token", json={"diet": "nonveg", "city": TEST_CITY})
    return {"Authorization": f"Bearer {token.json()['token']}"}


def _statuses(responses: list[Any]) -> Counter[int]:
    return Counter(response.status_code for response in responses)


async def test_parallel_adds_never_mix_restaurants(shop: FastAPI, http: AsyncClient) -> None:
    catalog = Catalog(shop.state.db.sessionmaker)
    dishes = [await catalog.dish(await catalog.restaurant()) for _ in range(ATTEMPTS)]
    headers = await _guest(http)
    responses = await asyncio.gather(
        *(
            http.post("/api/cart/items", json={"dish_id": dish.external_id}, headers=headers)
            for dish in dishes
        )
    )
    assert _statuses(responses) == {200: 1, 409: ATTEMPTS - 1}
    assert len((await http.get("/api/cart", headers=headers)).json()["items"]) == 1


async def test_parallel_adds_of_one_dish_are_all_counted(shop: FastAPI, http: AsyncClient) -> None:
    catalog = Catalog(shop.state.db.sessionmaker)
    dish = await catalog.dish(await catalog.restaurant())
    headers = await _guest(http)
    responses = await asyncio.gather(
        *(
            http.post("/api/cart/items", json={"dish_id": dish.external_id}, headers=headers)
            for _ in range(ATTEMPTS)
        )
    )
    assert _statuses(responses) == {200: ATTEMPTS}
    items = (await http.get("/api/cart", headers=headers)).json()["items"]
    assert [item["quantity"] for item in items] == [ATTEMPTS]


async def test_group_cap_and_checkout_hold_under_parallel_requests(
    shop: FastAPI, http: AsyncClient
) -> None:
    shop.state.settings.group_order_max_items = 2
    catalog = Catalog(shop.state.db.sessionmaker)
    restaurant = await catalog.restaurant()
    dish = await catalog.dish(restaurant)
    headers = await _guest(http)
    group = await http.post(
        "/api/group-orders", json={"restaurant_id": restaurant.external_id}, headers=headers
    )
    items_url = f"/api/public/group-orders/{group.json()['share_code']}/items"
    body = {"participant_name": "Guest", "dish_id": dish.external_id}
    added = await asyncio.gather(*(http.post(items_url, json=body) for _ in range(ATTEMPTS)))
    assert _statuses(added) == {200: 2, 409: ATTEMPTS - 2}
    checkout_url = f"/api/group-orders/{group.json()['id']}/checkout"
    checkouts = await asyncio.gather(
        *(http.post(checkout_url, headers=headers) for _ in range(ATTEMPTS))
    )
    assert _statuses(checkouts) == {200: 1, 409: ATTEMPTS - 1}


async def test_tracking_cannot_undo_a_cancellation(
    shop: FastAPI, http: AsyncClient, clock: FrozenClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = await _guest(http)
    order = await place_order(http, Catalog(shop.state.db.sessionmaker), headers)
    url = f"/api/orders/{order['order_id']}"
    clock.advance(seconds=shop.state.settings.order_sim_step_seconds)
    read_order = CommerceService._owned_order
    cancelled: list[int] = []

    async def read_then_cancel(
        self: CommerceService, order_id: Any, *, lock: bool = False
    ) -> Order:
        found = await read_order(self, order_id, lock=lock)
        if not lock and not cancelled:
            cancelled.append(0)
            cancelled[0] = (await http.post(f"{url}/cancel", headers=headers)).status_code
        return found

    monkeypatch.setattr(CommerceService, "_owned_order", read_then_cancel)
    tracked = await http.get(url, headers=headers)
    assert cancelled == [200]
    assert tracked.json()["status"] == "CANCELLED"
    assert (await http.get(url, headers=headers)).json()["status"] == "CANCELLED"
