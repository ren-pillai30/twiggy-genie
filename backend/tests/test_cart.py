from datetime import time
from decimal import Decimal

from httpx import AsyncClient

from tests.conftest import Catalog, FrozenClock, TokenFactory


async def test_veg_user_cannot_add_nonveg(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    restaurant = await catalog.restaurant()
    chicken = await catalog.dish(restaurant, name="Chicken Biryani", diet_type="nonveg")
    headers = await eval_user(diet="veg")
    response = await client.post(
        "/api/cart/items", json={"dish_id": chicken.external_id}, headers=headers
    )
    assert response.status_code == 400
    assert response.json()["ok"] is False
    assert response.json()["code"] == "DIET_VIOLATION"


async def test_jain_user_requires_jain_flag(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    restaurant = await catalog.restaurant()
    plain_veg = await catalog.dish(restaurant, name="Aloo Gobi", diet_type="veg", is_jain=False)
    jain_dish = await catalog.dish(restaurant, name="Jain Dal", diet_type="veg", is_jain=True)
    headers = await eval_user(diet="jain")
    rejected = await client.post(
        "/api/cart/items", json={"dish_id": plain_veg.external_id}, headers=headers
    )
    accepted = await client.post(
        "/api/cart/items", json={"dish_id": jain_dish.external_id}, headers=headers
    )
    assert rejected.json()["code"] == "DIET_VIOLATION"
    assert accepted.status_code == 200


async def test_eggetarian_allows_egg_but_not_meat(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    restaurant = await catalog.restaurant()
    omelette = await catalog.dish(restaurant, name="Masala Omelette", diet_type="eggetarian")
    mutton = await catalog.dish(restaurant, name="Mutton Rogan Josh", diet_type="nonveg")
    headers = await eval_user(diet="eggetarian")
    ok = await client.post(
        "/api/cart/items", json={"dish_id": omelette.external_id}, headers=headers
    )
    bad = await client.post(
        "/api/cart/items", json={"dish_id": mutton.external_id}, headers=headers
    )
    assert ok.status_code == 200
    assert bad.json()["code"] == "DIET_VIOLATION"


async def test_allergen_synonym_in_allergen_list_blocks(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    restaurant = await catalog.restaurant()
    dish = await catalog.dish(restaurant, name="Veg Kurma", allergens=["Groundnut"])
    headers = await eval_user(allergens=["peanut"])
    response = await client.post(
        "/api/cart/items", json={"dish_id": dish.external_id}, headers=headers
    )
    assert response.status_code == 400
    assert response.json()["code"] == "ALLERGEN_VIOLATION"
    assert response.json()["details"]["allergens"] == ["peanut"]


async def test_allergen_in_dish_name_blocks_even_without_tags(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    restaurant = await catalog.restaurant()
    dish = await catalog.dish(restaurant, name="Paneer Tikka", allergens=[])
    headers = await eval_user(diet="veg", allergens=["dairy"])
    response = await client.post(
        "/api/cart/items", json={"dish_id": dish.external_id}, headers=headers
    )
    assert response.json()["code"] == "ALLERGEN_VIOLATION"


async def test_closed_flag_blocks_add(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    restaurant = await catalog.restaurant(is_open=False)
    dish = await catalog.dish(restaurant)
    headers = await eval_user()
    response = await client.post(
        "/api/cart/items", json={"dish_id": dish.external_id}, headers=headers
    )
    assert response.status_code == 409
    assert response.json()["code"] == "RESTAURANT_CLOSED"


async def test_outside_hours_blocks_add(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory, clock: FrozenClock
) -> None:
    restaurant = await catalog.restaurant(open_time=time(18, 0), close_time=time(23, 0))
    dish = await catalog.dish(restaurant)
    headers = await eval_user()
    clock.set_local(13, 0)
    closed = await client.post(
        "/api/cart/items", json={"dish_id": dish.external_id}, headers=headers
    )
    clock.set_local(19, 0)
    opened = await client.post(
        "/api/cart/items", json={"dish_id": dish.external_id}, headers=headers
    )
    assert closed.json()["code"] == "RESTAURANT_CLOSED"
    assert opened.status_code == 200


async def test_restaurant_conflict_and_replace(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    first = await catalog.restaurant(name="First")
    second = await catalog.restaurant(name="Second")
    dish_a = await catalog.dish(first)
    dish_b = await catalog.dish(second)
    headers = await eval_user()
    await client.post("/api/cart/items", json={"dish_id": dish_a.external_id}, headers=headers)
    conflict = await client.post(
        "/api/cart/items", json={"dish_id": dish_b.external_id}, headers=headers
    )
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "RESTAURANT_CONFLICT"
    assert conflict.json()["details"]["current_restaurant_name"] == "First"
    replaced = await client.post(
        "/api/cart/items",
        json={"dish_id": dish_b.external_id, "replace_cart": True},
        headers=headers,
    )
    cart = replaced.json()
    assert cart["restaurant_name"] == "Second"
    assert [item["dish_id"] for item in cart["items"]] == [dish_b.external_id]


async def test_quantity_accumulates_sets_and_is_bounded(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    restaurant = await catalog.restaurant()
    dish = await catalog.dish(restaurant, price=Decimal("150.50"))
    headers = await eval_user()
    dish_id = dish.external_id
    await client.post("/api/cart/items", json={"dish_id": dish_id, "quantity": 2}, headers=headers)
    added = await client.post(
        "/api/cart/items", json={"dish_id": dish_id, "quantity": 3}, headers=headers
    )
    assert added.json()["items"][0]["quantity"] == 5
    assert added.json()["subtotal"] == 752.5
    set_two = await client.post(
        "/api/cart/items",
        json={"dish_id": dish_id, "quantity": 2, "set_quantity": True},
        headers=headers,
    )
    assert set_two.json()["items"][0]["quantity"] == 2
    over = await client.post(
        "/api/cart/items", json={"dish_id": dish_id, "quantity": 19}, headers=headers
    )
    assert over.json()["code"] == "QUANTITY_LIMIT"
    for bad in (0, 21, -1):
        invalid = await client.post(
            "/api/cart/items", json={"dish_id": dish_id, "quantity": bad}, headers=headers
        )
        assert invalid.status_code == 422


async def test_update_remove_and_clear(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    restaurant = await catalog.restaurant()
    first = await catalog.dish(restaurant)
    second = await catalog.dish(restaurant)
    headers = await eval_user()
    for dish in (first, second):
        await client.post("/api/cart/items", json={"dish_id": dish.external_id}, headers=headers)
    patched = await client.patch(
        f"/api/cart/items/{first.external_id}", json={"quantity": 4}, headers=headers
    )
    assert {item["quantity"] for item in patched.json()["items"]} == {4, 1}
    removed = await client.delete(f"/api/cart/items/{second.external_id}", headers=headers)
    assert len(removed.json()["items"]) == 1
    cleared = await client.delete("/api/cart", headers=headers)
    assert cleared.json()["items"] == []
    missing = await client.delete(f"/api/cart/items/{second.external_id}", headers=headers)
    assert missing.status_code == 404


async def test_unavailable_dish_rejected(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    restaurant = await catalog.restaurant()
    dish = await catalog.dish(restaurant, is_available=False)
    headers = await eval_user()
    response = await client.post(
        "/api/cart/items", json={"dish_id": dish.external_id}, headers=headers
    )
    assert response.json()["code"] == "DISH_UNAVAILABLE"
