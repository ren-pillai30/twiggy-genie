from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient

from tests.conftest import Catalog, FrozenClock, TokenFactory


async def put(
    client: AsyncClient, headers: dict[str, str], dish_id: str, quantity: int = 1
) -> None:
    response = await client.post(
        "/api/cart/items", json={"dish_id": dish_id, "quantity": quantity}, headers=headers
    )
    assert response.status_code == 200, response.text


async def test_swap_keeps_quantity_and_skips_unsafe_options(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    place = await catalog.restaurant()
    elsewhere = await catalog.restaurant()
    current = await catalog.dish(place, name="Veg Curry", price=Decimal(300), spice_level=4)
    await catalog.dish(place, name="Peanut Curry", price=Decimal(50))
    await catalog.dish(place, name="Tagged Curry", price=Decimal(55), allergens=["peanut"])
    await catalog.dish(place, name="Chicken Curry", price=Decimal(60), diet_type="nonveg")
    await catalog.dish(place, name="Gone Curry", price=Decimal(70), is_available=False)
    await catalog.dish(elsewhere, name="Other Curry", price=Decimal(80))
    safe = await catalog.dish(place, name="Dal Curry", price=Decimal(200), spice_level=4)
    headers = await eval_user(diet="veg", allergens=["peanut"])
    await put(client, headers, current.external_id, 3)

    options = await client.get("/api/cart/swaps", headers=headers)
    assert options.json()["options"] == [
        {"dish_id": current.external_id, "kinds": ["less_spicy", "cheaper"]}
    ]
    url = f"/api/cart/items/{current.external_id}/swap"
    swapped = (await client.post(url, json={"kind": "cheaper"}, headers=headers)).json()
    assert swapped["replacement"]["dish_id"] == safe.external_id
    assert [(i["dish_id"], i["quantity"]) for i in swapped["cart"]["items"]] == [
        (safe.external_id, 3)
    ]
    again = f"/api/cart/items/{safe.external_id}/swap"
    nothing = (await client.post(again, json={"kind": "cheaper"}, headers=headers)).json()
    assert nothing["replacement"] is None
    assert nothing["cart"] == swapped["cart"]


async def test_swap_is_per_user_validated_and_blocked_when_closed(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory, clock: FrozenClock
) -> None:
    place = await catalog.restaurant()
    dish = await catalog.dish(place, price=Decimal(300))
    await catalog.dish(place, price=Decimal(100))
    owner, stranger = await eval_user(), await eval_user()
    await put(client, owner, dish.external_id)
    url = f"/api/cart/items/{dish.external_id}/swap"
    assert (await client.post(url, json={"kind": "cheaper"}, headers=stranger)).status_code == 404
    bad = await client.post(url, json={"kind": "tastier"}, headers=owner)
    assert bad.json()["ok"] is False
    clock.set_local(23, 30)
    closed = await client.post(url, json={"kind": "cheaper"}, headers=owner)
    assert closed.json()["code"] == "RESTAURANT_CLOSED"


async def test_combos_use_only_open_local_safe_restaurants(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    place = await catalog.restaurant()
    main = await catalog.dish(place, name="Veg Pulao", price=Decimal(150))
    side = await catalog.dish(place, name="Corn Chaat", price=Decimal(50))
    await catalog.dish(
        place, name="Chicken Pulao", price=Decimal(150), diet_type="nonveg", rating=5
    )
    await catalog.dish(place, name="Peanut Chaat", price=Decimal(40), rating=5)
    for overrides in ({"is_open": False}, {"city": "Pune"}):
        other = await catalog.restaurant(**overrides)
        await catalog.dish(other, name="Veg Pulao", price=Decimal(10))
        await catalog.dish(other, name="Corn Chaat", price=Decimal(10))
    headers = await eval_user(diet="veg", allergens=["peanut"])
    found = (await client.get("/api/combos?budget=200", headers=headers)).json()
    assert found["open_restaurants"] == 1
    assert [
        (c["restaurant_id"], [i["dish_id"] for i in c["items"]], c["total_amount"])
        for c in found["combos"]
    ] == [(place.external_id, [main.external_id, side.external_id], 200.0)]
    for query in ("budget=199.99", "budget=200&people=2"):
        assert (await client.get(f"/api/combos?{query}", headers=headers)).json()["combos"] == []


@pytest.mark.parametrize("query", ["", "budget=0", "budget=200&people=3", "budget=nan"])
async def test_combo_input_is_bounded(
    client: AsyncClient, eval_user: TokenFactory, query: str
) -> None:
    response = await client.get(f"/api/combos?{query}", headers=await eval_user())
    assert response.status_code in (400, 422)


async def test_adding_a_combo_goes_through_the_cart_checks(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    place, other = await catalog.restaurant(), await catalog.restaurant()
    main, side = await catalog.dish(place), await catalog.dish(place)
    unsafe = await catalog.dish(place, diet_type="nonveg")
    foreign = await catalog.dish(other)
    headers = await eval_user(diet="veg")

    async def add(*dishes: Any, replace: bool = False) -> tuple[int, dict[str, Any]]:
        response = await client.post(
            "/api/combos/cart",
            json={"items": [{"dish_id": d.external_id} for d in dishes], "replace_cart": replace},
            headers=headers,
        )
        return response.status_code, response.json()

    assert (await add(main, unsafe))[1]["code"] == "DIET_VIOLATION"
    assert (await add(main, foreign))[0] == 400
    assert (await client.get("/api/cart", headers=headers)).json()["items"] == []
    await put(client, headers, foreign.external_id)
    assert (await add(main, side))[1]["code"] == "RESTAURANT_CONFLICT"
    status, cart = await add(main, side, replace=True)
    assert (status, {i["dish_id"] for i in cart["items"]}) == (
        200,
        {main.external_id, side.external_id},
    )
    assert (await add(main, side))[1]["item_count"] == 4


async def test_safety_shield_counts_the_dishes_the_guardrails_reject(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    place = await catalog.restaurant()
    await catalog.dish(place)
    await catalog.dish(place, diet_type="nonveg")
    await catalog.dish(place, name="Peanut Rice")
    await catalog.dish(place, name="Peanut Chicken", diet_type="nonveg")
    await catalog.dish(await catalog.restaurant(city="Pune"), diet_type="nonveg")
    strict = await eval_user(diet="veg", allergens=["peanut"])
    assert (await client.get("/api/safety-shield", headers=strict)).json() == {
        "city": "Bengaluru",
        "checked_count": 4,
        "blocked_count": 3,
        "diet_count": 2,
        "allergen_count": 2,
    }
    relaxed = await client.get("/api/safety-shield", headers=await eval_user())
    assert relaxed.json()["blocked_count"] == 0
    assert (await client.get("/api/safety-shield")).status_code == 401
