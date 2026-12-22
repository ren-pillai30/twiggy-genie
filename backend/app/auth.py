import uuid
from contextvars import ContextVar, Token
from datetime import datetime, timedelta
from functools import lru_cache

import bcrypt
import jwt

from app.config import Settings
from app.errors import AuthenticationFailed

REQUIRED_CLAIMS = ("exp", "iat", "sub")

_current_user_id: ContextVar[uuid.UUID | None] = ContextVar("current_user_id", default=None)


def hash_password(password: str, rounds: int) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=rounds)).decode()


@lru_cache(maxsize=4)
def _dummy_hash(rounds: int) -> bytes:
    return bcrypt.hashpw(uuid.uuid4().bytes, bcrypt.gensalt(rounds=rounds))


def verify_password(password: str, password_hash: str | None, rounds: int) -> bool:
    encoded = password.encode()
    candidate = encoded[:72]
    if password_hash is None or len(encoded) > 72:
        bcrypt.checkpw(candidate, _dummy_hash(rounds))
        return False
    try:
        return bcrypt.checkpw(candidate, password_hash.encode())
    except ValueError:
        return False


def create_access_token(user_id: uuid.UUID, settings: Settings, now: datetime) -> str:
    payload = {
        "sub": str(user_id),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_ttl_minutes)).timestamp()),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(
        payload, settings.jwt_secret.get_secret_value(), algorithm=settings.jwt_algorithm
    )


def decode_access_token(token: str, settings: Settings) -> uuid.UUID:
    try:
        header = jwt.get_unverified_header(token)
        if header.get("alg") != settings.jwt_algorithm:
            raise AuthenticationFailed("Invalid token.")
        claims = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            options={"require": list(REQUIRED_CLAIMS)},
        )
        return uuid.UUID(str(claims["sub"]))
    except (jwt.PyJWTError, ValueError, TypeError) as exc:
        raise AuthenticationFailed("Invalid token.") from exc


def bind_user(user_id: uuid.UUID) -> Token[uuid.UUID | None]:
    return _current_user_id.set(user_id)


def current_user_id() -> uuid.UUID:
    user_id = _current_user_id.get()
    if user_id is None:
        raise AuthenticationFailed("Authentication required.")
    return user_id
