import asyncio
import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.rate_limit import limit
from app.schemas import HealthOut, ReadyOut

logger = logging.getLogger("twiggy.health")

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthOut)
async def health() -> HealthOut:
    return HealthOut(status="ok")


@router.get("/ready", response_model=ReadyOut)
@limit("ready")
async def ready(request: Request) -> ReadyOut | JSONResponse:
    state = request.app.state
    try:
        async with (
            asyncio.timeout(state.settings.readiness_timeout_seconds),
            state.services() as service,
        ):
            readiness: ReadyOut = await service.ready()
            return readiness
    except Exception as exc:
        logger.warning("not_ready", extra={"error_code": type(exc).__name__})
        return JSONResponse(status_code=503, content={"status": "degraded", "database": "error"})
