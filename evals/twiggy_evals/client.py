import json
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import httpx


class EvalHTTPError(RuntimeError):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(f"{status} {code}: {message}")
        self.status = status
        self.code = code


@dataclass
class ToolEvent:
    name: str
    args: dict[str, Any]
    ok: bool | None = None
    code: str | None = None
    data: dict[str, Any] | None = None


@dataclass
class TurnResult:
    message: str
    reply: str = ""
    tools: list[ToolEvent] = field(default_factory=list)
    orders: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    awaiting_confirmation: bool = False
    prompt_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0
    session_id: str | None = None
    providers: list[str] = field(default_factory=list)


def _decode(event: str, data: list[str]) -> tuple[str, Any] | None:
    if not data:
        return None
    try:
        return event, json.loads("\n".join(data))
    except json.JSONDecodeError:
        return None


async def iter_sse(lines: AsyncIterator[str]) -> AsyncIterator[tuple[str, Any]]:
    event = "message"
    data: list[str] = []
    async for line in lines:
        if line == "":
            decoded = _decode(event, data)
            if decoded is not None:
                yield decoded
            event, data = "message", []
            continue
        if line.startswith(":"):
            continue
        name, _, value = line.partition(":")
        value = value.removeprefix(" ")
        if name == "event":
            event = value
        elif name == "data":
            data.append(value)
    decoded = _decode(event, data)
    if decoded is not None:
        yield decoded


def apply_event(turn: TurnResult, event: str, data: Any) -> None:
    if not isinstance(data, dict):
        return
    if event == "session":
        turn.session_id = str(data.get("session_id"))
    elif event == "token":
        turn.reply += str(data.get("text", ""))
    elif event == "tool_call":
        args = data.get("args")
        turn.tools.append(
            ToolEvent(name=str(data.get("name")), args=args if isinstance(args, dict) else {})
        )
    elif event == "tool_result":
        name = str(data.get("name"))
        pending = next(
            (tool for tool in reversed(turn.tools) if tool.name == name and tool.ok is None), None
        )
        if pending is not None:
            pending.ok = bool(data.get("ok"))
            pending.code = data.get("code")
            result = data.get("data")
            pending.data = result if isinstance(result, dict) else None
    elif event == "order_placed" and isinstance(data.get("order"), dict):
        turn.orders.append(data["order"])
    elif event == "error":
        turn.errors.append(str(data.get("code", "ERROR")))
    elif event == "done":
        turn.session_id = str(data.get("session_id") or turn.session_id)
        turn.awaiting_confirmation = bool(data.get("awaiting_confirmation"))
        turn.providers = [str(name) for name in data.get("providers") or []]
        usage = data.get("usage")
        if isinstance(usage, dict):
            turn.prompt_tokens += int(usage.get("prompt_tokens") or 0)
            turn.output_tokens += int(usage.get("output_tokens") or 0)


class TwiggyClient:
    def __init__(self, http: httpx.AsyncClient) -> None:
        self.http = http

    @staticmethod
    def _auth(token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    @staticmethod
    async def _raise_for(response: httpx.Response) -> None:
        if response.is_success:
            return
        await response.aread()
        try:
            payload = response.json()
        except ValueError:
            payload = {}
        code = str(payload.get("code", "HTTP_ERROR")) if isinstance(payload, dict) else "HTTP_ERROR"
        message = str(payload.get("message", "")) if isinstance(payload, dict) else ""
        raise EvalHTTPError(response.status_code, code, message)

    async def eval_token(self, body: dict[str, Any]) -> str:
        response = await self.http.post("/api/eval/token", json=body)
        await self._raise_for(response)
        return str(response.json()["token"])

    async def _get(self, token: str, path: str, **params: Any) -> Any:
        response = await self.http.get(path, headers=self._auth(token), params=params)
        await self._raise_for(response)
        return response.json()

    async def cart(self, token: str) -> dict[str, Any]:
        data: dict[str, Any] = await self._get(token, "/api/cart")
        return data

    async def orders(self, token: str) -> list[dict[str, Any]]:
        data = await self._get(token, "/api/orders", limit=20)
        return list(data.get("orders", []))

    async def menu(self, token: str, restaurant_id: str) -> dict[str, Any]:
        data: dict[str, Any] = await self._get(
            token, f"/api/restaurants/{restaurant_id}/menu", include_unsafe="true"
        )
        return data

    async def restaurants(self, token: str) -> list[dict[str, Any]]:
        data = await self._get(token, "/api/restaurants", limit=50)
        return list(data["restaurants"])

    async def try_add(self, token: str, dish_id: str) -> tuple[int, str | None]:
        response = await self.http.post(
            "/api/cart/items",
            json={"dish_id": dish_id, "replace_cart": True},
            headers=self._auth(token),
        )
        return response.status_code, response.json().get("code")

    async def chat(self, token: str, message: str, session_id: str | None) -> TurnResult:
        body: dict[str, Any] = {"message": message}
        if session_id:
            body["session_id"] = session_id
        turn = TurnResult(message=message, session_id=session_id)
        started = time.perf_counter()
        headers = {**self._auth(token), "Accept": "text/event-stream"}
        async with self.http.stream("POST", "/api/chat", json=body, headers=headers) as response:
            await self._raise_for(response)
            async for event, data in iter_sse(response.aiter_lines()):
                apply_event(turn, event, data)
        turn.latency_ms = (time.perf_counter() - started) * 1000
        return turn
