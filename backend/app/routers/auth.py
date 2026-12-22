import hashlib

from fastapi import APIRouter, Request, status

from app.deps import AUTHENTICATED, Service
from app.rate_limit import enforce, limit
from app.schemas import (
    LoginRequest,
    ProfileUpdateRequest,
    SignupRequest,
    TokenResponse,
    UserOut,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/signup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
@limit("auth")
async def signup(request: Request, body: SignupRequest, service: Service) -> TokenResponse:
    return await service.signup(body)


@router.post("/login", response_model=TokenResponse)
@limit("auth")
async def login(request: Request, body: LoginRequest, service: Service) -> TokenResponse:
    enforce("login_account", hashlib.sha256(body.email.lower().encode()).hexdigest())
    return await service.login(body)


@router.get("/me", response_model=UserOut, dependencies=AUTHENTICATED)
async def me(service: Service) -> UserOut:
    return await service.me()


@router.patch("/me", response_model=UserOut, dependencies=AUTHENTICATED)
async def update_me(body: ProfileUpdateRequest, service: Service) -> UserOut:
    return await service.update_profile(body)
