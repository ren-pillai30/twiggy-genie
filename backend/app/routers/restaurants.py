from typing import Annotated

from fastapi import APIRouter, Query

from app.deps import AUTHENTICATED, RestaurantRefPath, Service
from app.schemas import MenuResponse, RestaurantSearchQuery, SearchRestaurantsResponse

router = APIRouter(prefix="/api/restaurants", tags=["restaurants"], dependencies=AUTHENTICATED)


@router.get("", response_model=SearchRestaurantsResponse)
async def search_restaurants(
    params: Annotated[RestaurantSearchQuery, Query()], service: Service
) -> SearchRestaurantsResponse:
    return await service.search_restaurants(params, favorites_only=params.favorites_only)


@router.get("/{restaurant_id}/menu", response_model=MenuResponse)
async def get_menu(
    restaurant_id: RestaurantRefPath, service: Service, include_unsafe: bool = False
) -> MenuResponse:
    return await service.get_menu(restaurant_id, include_unsafe)
