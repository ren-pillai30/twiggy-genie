import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Path, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app import rate_limit
from app.auth import bind_user, decode_access_token
from app.commerce import CommerceService
from app.config import Settings
from app.errors import AuthenticationFailed
from app.schemas import CATALOG_REF_PATTERN, MAX_DISH_REF, MAX_RESTAURANT_REF

bearer_scheme = HTTPBearer(auto_error=False)
READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def get_settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.db.sessionmaker() as session:
        yield session


async def get_service(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session, scope="function")],
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> CommerceService:
    return CommerceService(session, settings, request.app.state.clock)


async def authenticate(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> uuid.UUID:
    rate_limit.enforce("api_ip", rate_limit.client_ip(request))
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationFailed("Authentication required.")
    user_id = decode_access_token(credentials.credentials, settings)
    request.state.user_id = str(user_id)
    rate_limit.enforce("api_user", str(user_id))
    if request.method not in READ_METHODS:
        rate_limit.enforce("api_write", str(user_id))
    bind_user(user_id)
    return user_id


Service = Annotated[CommerceService, Depends(get_service)]
CurrentUserId = Annotated[uuid.UUID, Depends(authenticate)]
AUTHENTICATED = [Depends(authenticate)]
RestaurantRefPath = Annotated[
    str, Path(min_length=1, max_length=MAX_RESTAURANT_REF, pattern=CATALOG_REF_PATTERN)
]
DishRefPath = Annotated[
    str, Path(min_length=1, max_length=MAX_DISH_REF, pattern=CATALOG_REF_PATTERN)
]
