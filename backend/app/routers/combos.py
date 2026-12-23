from typing import Annotated

from fastapi import APIRouter, Query

from app.deps import AUTHENTICATED, Service
from app.schemas import AddComboRequest, CartView, ComboList, ComboQuery, SafetyShield

router = APIRouter(prefix="/api", dependencies=AUTHENTICATED)


@router.get("/combos", response_model=ComboList, tags=["combos"])
async def find_combos(params: Annotated[ComboQuery, Query()], service: Service) -> ComboList:
    return await service.find_combos(params.budget, params.people)


@router.post("/combos/cart", response_model=CartView, tags=["combos"])
async def add_combo(body: AddComboRequest, service: Service) -> CartView:
    return await service.add_combo(body)


@router.get("/safety-shield", response_model=SafetyShield, tags=["safety"])
async def safety_shield(service: Service) -> SafetyShield:
    return await service.safety_shield()
