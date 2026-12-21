from typing import Annotated

from fastapi import APIRouter, Query

from app.deps import AUTHENTICATED, RestaurantRefPath, Service
from app.schemas import MenuResponse, SearchRestaurantsRequest, SearchRestaurantsResponse

router = APIRouter(prefix="/api/restaurants", tags=["restaurants"], dependencies=AUTHENTICATED)


@router.get("", response_model=SearchRestaurantsResponse)
async def search_restaurants(
    params: Annotated[SearchRestaurantsRequest, Query()], service: Service
) -> SearchRestaurantsResponse:
    return await service.search_restaurants(params)


@router.get("/{restaurant_id}/menu", response_model=MenuResponse)
async def get_menu(
    restaurant_id: RestaurantRefPath, service: Service, include_unsafe: bool = False
) -> MenuResponse:
    return await service.get_menu(restaurant_id, include_unsafe)
