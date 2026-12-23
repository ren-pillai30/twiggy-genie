from fastapi import APIRouter

from app.deps import AUTHENTICATED, Service
from app.schemas import FavoriteList, FavoriteState

router = APIRouter(prefix="/api/favorites", tags=["favorites"], dependencies=AUTHENTICATED)


@router.get("", response_model=FavoriteList)
async def list_favorites(service: Service) -> FavoriteList:
    return await service.list_favorites()


@router.post("/{restaurant_id}", response_model=FavoriteState)
async def add_favorite(restaurant_id: str, service: Service) -> FavoriteState:
    return await service.add_favorite(restaurant_id)


@router.delete("/{restaurant_id}", response_model=FavoriteState)
async def remove_favorite(restaurant_id: str, service: Service) -> FavoriteState:
    return await service.remove_favorite(restaurant_id)
