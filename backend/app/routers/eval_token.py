from fastapi import APIRouter, Request

from app.deps import Service
from app.rate_limit import limit
from app.schemas import EvalTokenRequest, EvalTokenResponse

router = APIRouter(prefix="/api/eval", tags=["eval"])


@router.post("/token", response_model=EvalTokenResponse)
@limit("eval")
async def create_eval_token(
    request: Request, body: EvalTokenRequest, service: Service
) -> EvalTokenResponse:
    return await service.create_eval_user(body)
