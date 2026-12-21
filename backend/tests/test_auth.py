import time
import uuid
from collections.abc import Callable
from datetime import timedelta

import jwt
import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from pydantic import ValidationError

from app.auth import create_access_token, decode_access_token
from app.errors import AuthenticationFailed
from app.models import User, utcnow
from tests.conftest import TEST_CITY, TEST_SECRET, Catalog, TokenFactory, make_settings

TokenBuilder = Callable[[str, int], str]
OTHER_SECRET = "another-secret-" + "z" * 40


def _claims(sub: str | None, iat: int | None, exp: int) -> dict[str, object]:
    claims: dict[str, object] = {"exp": exp}
    if sub is not None:
        claims["sub"] = sub
    if iat is not None:
        claims["iat"] = iat
    return claims


INVALID_TOKENS: dict[str, TokenBuilder] = {
    "alg-none": lambda sub, now: jwt.encode(_claims(sub, now, now + 600), None, algorithm="none"),
    "hs512": lambda sub, now: jwt.encode(
        _claims(sub, now, now + 600), TEST_SECRET, algorithm="HS512"
    ),
    "wrong-secret": lambda sub, now: jwt.encode(
        _claims(sub, now, now + 600), OTHER_SECRET, algorithm="HS256"
    ),
    "missing-iat": lambda sub, now: jwt.encode(
        _claims(sub, None, now + 600), TEST_SECRET, algorithm="HS256"
    ),
    "missing-sub": lambda sub, now: jwt.encode(
        _claims(None, now, now + 600), TEST_SECRET, algorithm="HS256"
    ),
    "expired": lambda sub, now: jwt.encode(
        _claims(sub, now - 7200, now - 3600), TEST_SECRET, algorithm="HS256"
    ),
    "garbage-sub": lambda sub, now: jwt.encode(
        _claims("not-a-uuid", now, now + 600), TEST_SECRET, algorithm="HS256"
    ),
}


async def test_signup_login_me(client: AsyncClient) -> None:
    body = {
        "email": "Asha@Example.com",
        "password": "correct-horse-1",
        "diet": "veg",
        "allergens": ["Groundnut"],
        "city": "bengaluru",
    }
    signup = await client.post("/api/auth/signup", json=body)
    assert signup.status_code == 201
    login = await client.post(
        "/api/auth/login", json={"email": "asha@example.com", "password": "correct-horse-1"}
    )
    assert login.status_code == 200
    me = await client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {login.json()['token']}"}
    )
    assert me.status_code == 200
    profile = me.json()
    assert profile["email"] == "asha@example.com"
    assert profile["allergens"] == ["peanut"]
    assert profile["city"] == TEST_CITY
    assert profile["is_eval"] is False
    assert "password" not in str(profile)


async def test_duplicate_signup_conflicts(client: AsyncClient) -> None:
    body = {"email": "dup@example.com", "password": "password-123"}
    assert (await client.post("/api/auth/signup", json=body)).status_code == 201
    second = await client.post("/api/auth/signup", json=body)
    assert second.status_code == 409
    assert second.json()["code"] == "EMAIL_TAKEN"


async def test_login_errors_do_not_enumerate_users(client: AsyncClient) -> None:
    await client.post(
        "/api/auth/signup", json={"email": "real@example.com", "password": "password-123"}
    )
    wrong_password = await client.post(
        "/api/auth/login", json={"email": "real@example.com", "password": "nope-nope"}
    )
    unknown_user = await client.post(
        "/api/auth/login", json={"email": "ghost@example.com", "password": "nope-nope"}
    )
    assert wrong_password.status_code == unknown_user.status_code == 401
    assert wrong_password.json()["message"] == unknown_user.json()["message"]
    assert wrong_password.json()["code"] == unknown_user.json()["code"]


async def test_signup_rejects_unknown_fields_and_weak_password(client: AsyncClient) -> None:
    extra = await client.post(
        "/api/auth/signup",
        json={"email": "x@example.com", "password": "password-123", "is_eval": True},
    )
    weak = await client.post("/api/auth/signup", json={"email": "y@example.com", "password": "123"})
    assert extra.status_code == 422
    assert weak.status_code == 422
    assert "123" not in weak.text


async def test_eval_token_creates_fresh_isolated_users(
    client: AsyncClient, catalog: Catalog
) -> None:
    await catalog.restaurant(lat=12.0, lng=77.0)
    await catalog.restaurant(lat=13.0, lng=78.0)
    body = {"diet": "jain", "allergens": ["dairy"], "city": TEST_CITY, "budget": 500}
    first = await client.post("/api/eval/token", json=body)
    second = await client.post("/api/eval/token", json=body)
    assert first.status_code == second.status_code == 200
    assert set(first.json()) == {"token"}
    first_me = await client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {first.json()['token']}"}
    )
    second_me = await client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {second.json()['token']}"}
    )
    assert first_me.json()["id"] != second_me.json()["id"]
    assert first_me.json()["is_eval"] is True
    assert first_me.json()["diet"] == "jain"
    assert first_me.json()["budget"] == 500
    assert first_me.json()["allergens"] == ["dairy"]


async def test_eval_token_sets_city_centroid(
    client: AsyncClient, catalog: Catalog, app: FastAPI
) -> None:
    await catalog.restaurant(lat=12.0, lng=77.0)
    await catalog.restaurant(lat=13.0, lng=78.0)
    response = await client.post("/api/eval/token", json={"diet": "veg", "city": TEST_CITY})
    user_id = decode_access_token(response.json()["token"], make_settings())
    async with app.state.db.sessionmaker() as session:
        user = await session.get(User, user_id)
    assert user is not None
    assert user.lat == pytest.approx(12.5)
    assert user.lng == pytest.approx(77.5)


async def test_eval_token_validates_diet(client: AsyncClient) -> None:
    response = await client.post("/api/eval/token", json={"diet": "carnivore"})
    assert response.status_code == 422


@pytest.mark.filterwarnings("ignore::jwt.warnings.InsecureKeyLengthWarning")
@pytest.mark.parametrize("kind", sorted(INVALID_TOKENS))
async def test_rejects_invalid_tokens(
    client: AsyncClient, eval_user: TokenFactory, kind: str
) -> None:
    headers = await eval_user()
    subject = str(decode_access_token(headers["Authorization"].split()[1], make_settings()))
    forged = INVALID_TOKENS[kind](subject, int(time.time()))
    response = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert response.status_code == 401
    assert response.json()["code"] == "AUTHENTICATION_FAILED"


async def test_token_for_deleted_user_is_rejected(client: AsyncClient) -> None:
    token = create_access_token(uuid.uuid4(), make_settings(), utcnow())
    response = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


async def test_missing_token_is_rejected(client: AsyncClient) -> None:
    response = await client.get("/api/cart")
    assert response.status_code == 401


def test_weak_jwt_secret_fails_fast() -> None:
    with pytest.raises(ValidationError):
        make_settings(jwt_secret="too-short")


def test_wildcard_origin_rejected() -> None:
    with pytest.raises(ValidationError):
        make_settings(allowed_origins="*")


def test_bcrypt_cost_floor() -> None:
    with pytest.raises(ValidationError):
        make_settings(bcrypt_rounds=10)


def test_token_claims_and_ttl() -> None:
    settings = make_settings()
    user_id = uuid.uuid4()
    token = create_access_token(user_id, settings, utcnow())
    claims = jwt.decode(token, TEST_SECRET, algorithms=["HS256"])
    ttl = timedelta(minutes=settings.jwt_ttl_minutes).total_seconds()
    assert claims["exp"] - claims["iat"] == int(ttl)
    assert claims["sub"] == str(user_id)
    assert jwt.get_unverified_header(token)["alg"] == "HS256"
    with pytest.raises(AuthenticationFailed):
        decode_access_token(token + "x", settings)
