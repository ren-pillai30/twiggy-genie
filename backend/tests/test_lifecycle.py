from httpx import AsyncClient

from tests.conftest import Catalog, FrozenClock, TokenFactory
from tests.helpers import place_order


async def test_status_advances_with_time_and_persists_history(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory, clock: FrozenClock
) -> None:
    headers = await eval_user()
    order = await place_order(client, catalog, headers)
    url = f"/api/orders/{order['order_id']}"
    expected = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    for index, status in enumerate(expected):
        if index:
            clock.advance(seconds=10)
        tracked = (await client.get(url, headers=headers)).json()
        assert tracked["status"] == status
        assert [event["status"] for event in tracked["status_history"]] == expected[: index + 1]
    clock.advance(seconds=600)
    final = (await client.get(url, headers=headers)).json()
    assert final["status"] == "DELIVERED"
    assert len(final["status_history"]) == len(expected)


async def test_skipped_polls_backfill_history(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory, clock: FrozenClock
) -> None:
    headers = await eval_user()
    order = await place_order(client, catalog, headers)
    clock.advance(seconds=25)
    tracked = (await client.get(f"/api/orders/{order['order_id']}", headers=headers)).json()
    assert tracked["status"] == "PREPARING"
    assert [event["status"] for event in tracked["status_history"]] == [
        "PLACED",
        "ACCEPTED",
        "PREPARING",
    ]


async def test_cancel_allowed_early(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory, clock: FrozenClock
) -> None:
    headers = await eval_user()
    order = await place_order(client, catalog, headers)
    clock.advance(seconds=12)
    cancelled = await client.post(f"/api/orders/{order['order_id']}/cancel", headers=headers)
    assert cancelled.status_code == 200
    body = cancelled.json()
    assert body["status"] == "CANCELLED"
    assert body["can_cancel"] is False
    assert [event["status"] for event in body["status_history"]] == [
        "PLACED",
        "ACCEPTED",
        "CANCELLED",
    ]
    clock.advance(seconds=600)
    later = (await client.get(f"/api/orders/{order['order_id']}", headers=headers)).json()
    assert later["status"] == "CANCELLED"
    again = await client.post(f"/api/orders/{order['order_id']}/cancel", headers=headers)
    assert again.json()["code"] == "ORDER_NOT_CANCELLABLE"


async def test_cancel_rejected_once_preparing(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory, clock: FrozenClock
) -> None:
    headers = await eval_user()
    order = await place_order(client, catalog, headers)
    clock.advance(seconds=21)
    response = await client.post(f"/api/orders/{order['order_id']}/cancel", headers=headers)
    assert response.status_code == 409
    assert response.json()["code"] == "ORDER_NOT_CANCELLABLE"
    assert response.json()["details"]["status"] == "PREPARING"
