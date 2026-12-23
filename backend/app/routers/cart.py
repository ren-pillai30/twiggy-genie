from fastapi import APIRouter

from app.deps import AUTHENTICATED, DishRefPath, Service
from app.schemas import (
    AddToCartRequest,
    CartView,
    SwapOptionList,
    SwapRequest,
    SwapResponse,
    UpdateCartItemRequest,
)

router = APIRouter(prefix="/api/cart", tags=["cart"], dependencies=AUTHENTICATED)


@router.get("", response_model=CartView)
async def view_cart(service: Service) -> CartView:
    return await service.view_cart()


@router.post("/items", response_model=CartView)
async def add_to_cart(body: AddToCartRequest, service: Service) -> CartView:
    return await service.add_to_cart(body)


@router.get("/swaps", response_model=SwapOptionList)
async def swap_options(service: Service) -> SwapOptionList:
    return await service.swap_options()


@router.post("/items/{dish_id}/swap", response_model=SwapResponse)
async def swap_cart_item(dish_id: DishRefPath, body: SwapRequest, service: Service) -> SwapResponse:
    return await service.swap_cart_item(dish_id, body.kind)


@router.patch("/items/{dish_id}", response_model=CartView)
async def update_cart_item(
    dish_id: DishRefPath, body: UpdateCartItemRequest, service: Service
) -> CartView:
    return await service.update_cart_item(dish_id, body.quantity)


@router.delete("/items/{dish_id}", response_model=CartView)
async def remove_cart_item(dish_id: DishRefPath, service: Service) -> CartView:
    return await service.update_cart_item(dish_id, 0)


@router.delete("", response_model=CartView)
async def clear_cart(service: Service) -> CartView:
    return await service.clear_cart()
