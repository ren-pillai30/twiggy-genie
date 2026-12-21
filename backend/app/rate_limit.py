from collections.abc import Callable
from typing import Any, TypeVar, cast

from limits import parse
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.config import Settings

F = TypeVar("F", bound=Callable[..., Any])

limiter = Limiter(key_func=get_remote_address, headers_enabled=False)

_limits: dict[str, str] = {}


def configure(settings: Settings) -> None:
    limiter.enabled = settings.rate_limit_enabled
    _limits.update(
        auth=settings.rate_limit_auth,
        eval=settings.rate_limit_eval,
        chat=settings.rate_limit_chat,
        mcp=settings.rate_limit_mcp,
        public=settings.rate_limit_public,
    )


def limit(scope: str) -> Callable[[F], F]:
    return cast(Callable[[F], F], limiter.limit(lambda: _limits[scope]))


def hit(scope: str, key: str) -> bool:
    if not limiter.enabled:
        return True
    allowed: bool = limiter.limiter.hit(parse(_limits[scope]), scope, key)
    return allowed
