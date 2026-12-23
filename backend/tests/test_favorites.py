import pytest
from httpx import AsyncClient

from tests.conftest import Catalog, Headers, TokenFactory


async def saved(client: AsyncClient, headers: Headers) -> list[str]:
    response = await client.get("/api/favorites", headers=headers)
    assert response.status_code == 200, response.text
    return [item["restaurant_id"] for item in response.json()["favorites"]]


async def test_favorites_can_be_added_listed_and_removed(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    headers = await eval_user()
    kitchen = await catalog.restaurant(name="Dosa House")
    path = f"/api/favorites/{kitchen.external_id}"
    assert await saved(client, headers) == []
    for _ in range(2):
        added = await client.post(path, headers=headers)
        assert added.status_code == 200
        assert added.json() == {"restaurant_id": kitchen.external_id, "is_favorite": True}
    listed = (await client.get("/api/favorites", headers=headers)).json()["favorites"]
    assert [(item["restaurant_id"], item["restaurant_name"]) for item in listed] == [
        (kitchen.external_id, "Dosa House")
    ]
    for _ in range(2):
        removed = await client.delete(path, headers=headers)
        assert removed.status_code == 200
        assert removed.json() == {"restaurant_id": kitchen.external_id, "is_favorite": False}
    assert await saved(client, headers) == []


async def test_favorites_never_cross_users(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    alice, bob = await eval_user(), await eval_user()
    kitchen = await catalog.restaurant()
    await catalog.dish(kitchen)
    path = f"/api/favorites/{kitchen.external_id}"
    await client.post(path, headers=alice)
    assert await saved(client, bob) == []
    filtered = await client.get("/api/restaurants", params={"favorites_only": True}, headers=bob)
    assert filtered.json()["restaurants"] == []
    await client.delete(path, headers=bob)
    assert await saved(client, alice) == [kitchen.external_id]


@pytest.mark.parametrize("method", ["POST", "DELETE"])
@pytest.mark.parametrize("ref", ["R-missing", "bad%20id", "%00", "x" * 200])
async def test_favorites_reject_invalid_restaurants(
    client: AsyncClient, eval_user: TokenFactory, method: str, ref: str
) -> None:
    response = await client.request(method, f"/api/favorites/{ref}", headers=await eval_user())
    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"


@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", ""), ("POST", "/R001"), ("DELETE", "/R001")],
)
async def test_favorites_require_a_token(client: AsyncClient, method: str, path: str) -> None:
    assert (await client.request(method, f"/api/favorites{path}")).status_code == 401


async def test_search_can_be_limited_to_favorites(
    client: AsyncClient, catalog: Catalog, eval_user: TokenFactory
) -> None:
    headers = await eval_user(diet="veg")
    loved, other = await catalog.restaurant(), await catalog.restaurant()
    unsafe = await catalog.restaurant()
    await catalog.dish(loved)
    await catalog.dish(other)
    await catalog.dish(unsafe, diet_type="nonveg")
    for kitchen in (loved, unsafe):
        await client.post(f"/api/favorites/{kitchen.external_id}", headers=headers)
    response = await client.get(
        "/api/restaurants", params={"favorites_only": True}, headers=headers
    )
    assert [item["id"] for item in response.json()["restaurants"]] == [loved.external_id]
    everything = await client.get("/api/restaurants", headers=headers)
    assert len(everything.json()["restaurants"]) == 2
