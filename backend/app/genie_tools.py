import json
from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import Annotated, Any, TypeVar

from pydantic import BaseModel, Field

from app.commerce import CommerceService
from app.enums import DishDiet
from app.guardrails import sanitize_vendor_label
from app.schemas import GetMenuInput, MenuResponse, SearchRestaurantsRequest, ToolResult
from app.schemas import SearchRestaurantsResponse as SearchResponse
from app.tools import AGENT_TOOLS, ToolSpec

SEARCH = "search_restaurants"
MENU = "get_menu"
CATALOG_TOOLS = frozenset({SEARCH, MENU})
BRIEF_ITEMS = 5
MAX_PAGE = 50

Payload = dict[str, Any]
T = TypeVar("T")
PageNumber = Annotated[int, Field(ge=1, le=MAX_PAGE)]


class GenieSearchInput(SearchRestaurantsRequest):
    page: PageNumber = 1


class GenieMenuInput(GetMenuInput):
    page: PageNumber = 1


class GenieSearchPage(SearchResponse):
    page: int
    total: int
    more: bool


class GenieMenuPage(MenuResponse):
    page: int
    total: int
    more: bool


def _page(items: Sequence[T], page: int, size: int) -> tuple[list[T], bool]:
    end = page * size
    return list(items[end - size : end]), len(items) > end


async def _search(service: CommerceService, params: GenieSearchInput) -> BaseModel:
    size = min(params.limit or MAX_PAGE, service.settings.agent_search_page_size)
    request = SearchRestaurantsRequest(
        **params.model_dump(exclude={"page", "limit"}), limit=MAX_PAGE
    )
    found = await service.search_restaurants(request)
    shown, more = _page(found.restaurants, params.page, size)
    values = found.model_dump(exclude={"restaurants", "count"})
    return GenieSearchPage(
        **values,
        restaurants=shown,
        count=len(shown),
        page=params.page,
        total=len(found.restaurants),
        more=more,
    )


async def _menu(service: CommerceService, params: GenieMenuInput) -> BaseModel:
    menu = await service.get_menu(params.restaurant_id, params.include_unsafe)
    shown, more = _page(menu.dishes, params.page, service.settings.agent_menu_page_size)
    return GenieMenuPage(
        restaurant=menu.restaurant,
        hidden_unsafe_count=menu.hidden_unsafe_count,
        dishes=shown,
        page=params.page,
        total=len(menu.dishes),
        more=more,
    )


_OVERRIDES: dict[str, dict[str, Any]] = {
    SEARCH: {
        "description": "Find restaurants with dishes that are safe for the user's diet and "
        "allergens. open_now=true keeps only restaurants open right now. diet can only tighten. "
        "Results are paged: when more is true, page=2 returns the next ones.",
        "input_model": GenieSearchInput,
        "output_model": GenieSearchPage,
        "handler": _search,
    },
    MENU: {
        "description": "Get a restaurant's menu. Unsafe dishes are hidden unless include_unsafe "
        "is true. Results are paged: when more is true, page=2 returns the next dishes.",
        "input_model": GenieMenuInput,
        "output_model": GenieMenuPage,
        "handler": _menu,
    },
}

GENIE_TOOLS: tuple[ToolSpec, ...] = tuple(
    replace(spec, **_OVERRIDES.get(spec.name, {})) for spec in AGENT_TOOLS
)


def _number(value: float | None) -> float | int | None:
    return int(value) if value is not None and float(value).is_integer() else value


def _slim_restaurant(row: Payload) -> Payload:
    return {
        "id": row["id"],
        "name": row["name"],
        "cuisine": row["cuisines"],
        "rating": row["rating"],
        "price_from": _number(row["min_safe_price"]),
        "eta_min": row["eta_minutes"],
        "open_now": row["is_open_now"],
        "open_time": row["open_time"],
        "close_time": row["close_time"],
    }


def _slim_dish(row: Payload) -> Payload:
    slim = {
        "id": row["id"],
        "name": row["name"],
        "price": _number(row["price"]),
        "veg": row["diet_type"] == DishDiet.VEG.value,
        "jain": row["is_jain"],
        "spice_level": row["spice_level"],
        "allergens": row["allergens"],
        "rating": row["rating"],
    }
    if row["diet_type"] == DishDiet.EGGETARIAN.value:
        slim["egg"] = True
    if not row["safe_for_user"]:
        slim["blocked_reasons"] = row["blocked_reasons"]
    return slim


def _slim_search(data: Payload) -> Payload:
    return {
        "city": data["applied_city"],
        "restaurants": [
            _slim_restaurant(row) | ({} if data["applied_city"] else {"city": row["city"]})
            for row in data["restaurants"]
        ],
        "page": data["page"],
        "total": data["total"],
        "more": data["more"],
    }


def _slim_menu(data: Payload) -> Payload:
    return {
        "restaurant": _slim_restaurant(data["restaurant"]),
        "dishes": [_slim_dish(row) for row in data["dishes"]],
        "hidden_unsafe_count": data["hidden_unsafe_count"],
        "page": data["page"],
        "total": data["total"],
        "more": data["more"],
    }


_SLIMMERS: dict[str, Callable[[Payload], Payload]] = {SEARCH: _slim_search, MENU: _slim_menu}


def llm_payload(name: str, result: ToolResult[Any]) -> Payload:
    payload = result.model_dump(mode="json", exclude_none=not result.ok)
    if not result.ok:
        return payload
    slim = _SLIMMERS.get(name)
    data = payload["data"]
    return {"ok": True, "data": slim(data) if slim else data}


def _label(row: Payload) -> str:
    return f"{json.dumps(sanitize_vendor_label(row['name']), ensure_ascii=False)} ({row['id']})"


def brief(name: str, payload: Payload) -> str | None:
    if name not in CATALOG_TOOLS or not payload.get("ok"):
        return None
    data = payload["data"]
    if name == SEARCH:
        rows, heading = data["restaurants"], "restaurants found"
    else:
        rows = sorted(data["dishes"], key=lambda row: -(row["rating"] or 0))
        heading = f"dishes at {_label(data['restaurant'])}"
    names = ", ".join(
        _label(row) + (f" ₹{row['price']}" if name == MENU else "") for row in rows[:BRIEF_ITEMS]
    )
    hidden = data["total"] - min(len(rows), BRIEF_ITEMS)
    return f"{heading}: {names or 'none'}" + (f" and {hidden} more" if names and hidden else "")
