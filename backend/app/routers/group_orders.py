import uuid
from typing import Annotated

from fastapi import APIRouter, Path, Request, status

from app.deps import AUTHENTICATED, Service
from app.rate_limit import limit
from app.schemas import (
    CartView,
    CreateGroupOrderRequest,
    GroupItemRequest,
    GroupOrderOut,
    PublicGroupMenu,
    PublicGroupOrderOut,
)

router = APIRouter(prefix="/api/group-orders", tags=["group-orders"], dependencies=AUTHENTICATED)
public_router = APIRouter(prefix="/api/public/group-orders", tags=["group-orders"])

ShareCode = Annotated[str, Path(min_length=8, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")]


@router.post("", response_model=GroupOrderOut, status_code=status.HTTP_201_CREATED)
async def create_group_order(body: CreateGroupOrderRequest, service: Service) -> GroupOrderOut:
    return await service.create_group_order(body)


@router.get("/{group_id}", response_model=GroupOrderOut)
async def get_group_order(group_id: uuid.UUID, service: Service) -> GroupOrderOut:
    return await service.get_group_order(group_id)


@router.post("/{group_id}/checkout", response_model=CartView)
async def checkout_group_order(group_id: uuid.UUID, service: Service) -> CartView:
    return await service.checkout_group_order(group_id)


@public_router.get("/{share_code}", response_model=PublicGroupOrderOut)
@limit("public")
async def view_public_group_order(
    request: Request, share_code: ShareCode, service: Service
) -> PublicGroupOrderOut:
    return await service.public_group_order(share_code)


@public_router.get("/{share_code}/menu", response_model=PublicGroupMenu)
@limit("public")
async def view_public_group_menu(
    request: Request, share_code: ShareCode, service: Service
) -> PublicGroupMenu:
    return await service.public_group_menu(share_code)


@public_router.post("/{share_code}/items", response_model=PublicGroupOrderOut)
@limit("public")
async def add_public_group_item(
    request: Request, share_code: ShareCode, body: GroupItemRequest, service: Service
) -> PublicGroupOrderOut:
    return await service.add_group_item(share_code, body)
