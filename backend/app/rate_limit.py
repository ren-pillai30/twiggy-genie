import ipaddress
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, TypeVar, cast

from limits import parse_many
from slowapi import Limiter
from starlette.requests import HTTPConnection

from app.config import Settings
from app.errors import RateLimited

IPV6_CLIENT_PREFIX = 64

F = TypeVar("F", bound=Callable[..., Any])

_limits: dict[str, str] = {}
_active: Counter[tuple[str, str]] = Counter()
_ip_header: dict[str, str | None] = {"name": None}


def _normalize_ip(value: str) -> str | None:
    try:
        address = ipaddress.ip_address(value.strip())
    except ValueError:
        return None
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is not None:
            return str(address.ipv4_mapped)
        return str(ipaddress.ip_network((address, IPV6_CLIENT_PREFIX), strict=False))
    return str(address)


def client_ip(request: HTTPConnection) -> str:
    name = _ip_header["name"]
    if name is not None:
        forwarded = _normalize_ip(request.headers.get(name, ""))
        if forwarded is not None:
            return forwarded
    host = request.client.host if request.client else "unknown"
    return _normalize_ip(host) or host


limiter = Limiter(key_func=client_ip, headers_enabled=False)


def configure(settings: Settings) -> None:
    limiter.enabled = settings.rate_limit_enabled
    _ip_header["name"] = settings.trusted_ip_header
    _limits.update(
        auth=settings.rate_limit_auth,
        login_account=settings.rate_limit_login_account,
        eval=settings.rate_limit_eval,
        chat=settings.rate_limit_chat,
        chat_user=settings.rate_limit_chat_user,
        chat_global=settings.rate_limit_chat_global,
        mcp=settings.rate_limit_mcp,
        mcp_user=settings.rate_limit_mcp_user,
        public=settings.rate_limit_public,
        api_ip=settings.rate_limit_api_ip,
        api_user=settings.rate_limit_api_user,
        api_write=settings.rate_limit_api_write,
        ready=settings.rate_limit_ready,
    )


def limit(scope: str) -> Callable[[F], F]:
    return cast(Callable[[F], F], limiter.limit(lambda: _limits[scope]))


def hit(scope: str, key: str) -> bool:
    if not limiter.enabled:
        return True
    return all(limiter.limiter.hit(item, scope, key) for item in parse_many(_limits[scope]))


def enforce(scope: str, key: str) -> None:
    if not hit(scope, key):
        raise RateLimited()


@contextmanager
def slot(scope: str, key: str, maximum: int) -> Iterator[None]:
    entry = (scope, key)
    if _active[entry] >= maximum:
        raise RateLimited("Too many open streams. Close one and try again.")
    _active[entry] += 1
    try:
        yield
    finally:
        _active[entry] -= 1
        if _active[entry] <= 0:
            del _active[entry]
