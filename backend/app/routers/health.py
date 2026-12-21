from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.deps import Service
from app.schemas import HealthOut

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthOut)
async def health(service: Service) -> HealthOut | JSONResponse:
    try:
        return await service.health()
    except Exception:
        return JSONResponse(status_code=503, content={"status": "degraded", "database": "error"})
