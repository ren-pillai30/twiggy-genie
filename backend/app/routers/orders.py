import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Query, status

from app.deps import AUTHENTICATED, Service
from app.schemas import (
    OrderDetail,
    OrderList,
    OrderSplit,
    PlaceOrderBody,
    PreviewOrderResponse,
    ReorderRequest,
    ReorderResponse,
    UsualOrderList,
)

router = APIRouter(prefix="/api/orders", tags=["orders"], dependencies=AUTHENTICATED)

IdempotencyKey = Annotated[
    str | None,
    Header(alias="Idempotency-Key", min_length=8, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$"),
]


@router.post("/preview", response_model=PreviewOrderResponse)
async def preview_order(service: Service) -> PreviewOrderResponse:
    return await service.preview_order()


@router.post("", response_model=OrderDetail, status_code=status.HTTP_201_CREATED)
async def place_order(
    body: PlaceOrderBody, service: Service, idempotency_key: IdempotencyKey = None
) -> OrderDetail:
    return await service.place_order(body, idempotency_key, body.delivery_instructions)


@router.get("", response_model=OrderList)
async def list_orders(
    service: Service, limit: Annotated[int, Query(ge=1, le=50)] = 20
) -> OrderList:
    return await service.list_orders(limit)


@router.get("/usual", response_model=UsualOrderList)
async def usual_orders(
    service: Service, limit: Annotated[int, Query(ge=1, le=10)] = 3
) -> UsualOrderList:
    return await service.usual_orders(limit)


@router.post("/{order_id}/reorder", response_model=ReorderResponse)
async def reorder(order_id: uuid.UUID, body: ReorderRequest, service: Service) -> ReorderResponse:
    return await service.reorder(order_id, body.replace_cart)


@router.get("/{order_id}/split", response_model=OrderSplit)
async def order_split(order_id: uuid.UUID, service: Service) -> OrderSplit:
    return await service.order_split(order_id)


@router.get("/{order_id}", response_model=OrderDetail)
async def track_order(order_id: uuid.UUID, service: Service) -> OrderDetail:
    return await service.track_order(order_id)


@router.post("/{order_id}/cancel", response_model=OrderDetail)
async def cancel_order(order_id: uuid.UUID, service: Service) -> OrderDetail:
    return await service.cancel_order(order_id)
