import json
import uuid
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Any

import httpx

from app.config import Settings
from app.llm import (
    TIMEOUT_STATUS,
    TRANSPORT_ERRORS,
    TRANSPORT_TIMEOUTS,
    LLMError,
    LLMMessage,
    StreamItem,
    TextDelta,
    ToolCall,
    Usage,
    tool_parameters,
)
from app.tools import ToolSpec

GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
DATA_PREFIX = "data:"
STREAM_END = "[DONE]"


@dataclass
class _PendingCall:
    id: str = ""
    name: str = ""
    arguments: str = ""

    def merge(self, delta: dict[str, Any]) -> None:
        function = delta.get("function") or {}
        self.id = delta.get("id") or self.id
        self.name = function.get("name") or self.name
        self.arguments += function.get("arguments") or ""

    def finish(self) -> ToolCall:
        try:
            args = json.loads(self.arguments or "{}")
        except ValueError as exc:
            raise LLMError("The tool call was malformed.", transient=True) from exc
        if not self.name or not isinstance(args, dict | None):
            raise LLMError("The tool call was malformed.", transient=True)
        return ToolCall(id=self.id or uuid.uuid4().hex, name=self.name, args=args or {})


def _message(message: LLMMessage) -> dict[str, Any]:
    if message.role == "tool" and message.tool_call is not None:
        return {
            "role": "tool",
            "tool_call_id": message.tool_call.id,
            "name": message.tool_call.name,
            "content": json.dumps(message.tool_result or {}, ensure_ascii=False),
        }
    if message.role == "user":
        return {"role": "user", "content": message.text}
    payload: dict[str, Any] = {"role": "assistant", "content": message.text or None}
    if message.tool_calls:
        payload["tool_calls"] = [
            {
                "id": call.id,
                "type": "function",
                "function": {
                    "name": call.name,
                    "arguments": json.dumps(call.args, ensure_ascii=False, default=str),
                },
            }
            for call in message.tool_calls
        ]
    return payload


def chat_messages(
    system: str, context: str, messages: Sequence[LLMMessage]
) -> list[dict[str, Any]]:
    converted = [_message(message) for message in messages]
    for item in reversed(converted):
        if item["role"] == "user":
            item["content"] = f"{item['content']}\n\n{context}"
            break
    return [{"role": "system", "content": system}, *converted]


def _usage(chunk: dict[str, Any]) -> Usage | None:
    raw = chunk.get("usage") or (chunk.get("x_groq") or {}).get("usage")
    if not raw:
        return None
    return Usage(
        prompt_tokens=int(raw.get("prompt_tokens") or 0),
        output_tokens=int(raw.get("completion_tokens") or 0),
    )


def _seconds(value: str | None) -> float | None:
    try:
        return None if value is None else float(value)
    except ValueError:
        return None


async def _failure(response: httpx.Response) -> LLMError:
    status = response.status_code
    try:
        error = json.loads(await response.aread())["error"]
        name = error.get("code") or error.get("type")
        invalid_call = status == httpx.codes.BAD_REQUEST and (
            error.get("code") == "tool_use_failed" or "failed_generation" in error
        )
    except (ValueError, KeyError, TypeError, AttributeError):
        name, invalid_call = None, False
    return LLMError(
        f"Language model error ({status}).",
        status=status,
        transient=invalid_call,
        retry_after=_seconds(response.headers.get("retry-after")),
        provider_error=name,
    )


async def _chunks(response: httpx.Response) -> AsyncIterator[dict[str, Any]]:
    async for line in response.aiter_lines():
        if not line.startswith(DATA_PREFIX):
            continue
        data = line.removeprefix(DATA_PREFIX).strip()
        if data == STREAM_END:
            return
        try:
            chunk = json.loads(data)
        except ValueError as exc:
            raise LLMError("The language model stream was malformed.") from exc
        if chunk.get("error"):
            raise LLMError("The language model stream failed.")
        yield chunk


class GroqClient:
    def __init__(
        self, settings: Settings, model: str, http: httpx.AsyncClient | None = None
    ) -> None:
        if settings.groq_api_key is None:
            raise LLMError("The fallback language model is not configured.", status=503)
        self.model = model
        self.label = f"groq/{model}"
        self.temperature = settings.llm_temperature
        self.max_output_tokens = settings.llm_max_output_tokens
        self._headers = {"Authorization": f"Bearer {settings.groq_api_key.get_secret_value()}"}
        self.http = http or httpx.AsyncClient(
            timeout=httpx.Timeout(
                settings.llm_timeout_seconds, connect=settings.llm_connect_timeout_seconds
            ),
            follow_redirects=False,
        )

    def _body(
        self, system: str, context: str, messages: Sequence[LLMMessage], tools: Sequence[ToolSpec]
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": chat_messages(system, context, messages),
            "temperature": self.temperature,
            "max_completion_tokens": self.max_output_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if tools:
            body["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": spec.name,
                        "description": spec.description,
                        "parameters": tool_parameters(spec),
                    },
                }
                for spec in tools
            ]
        return body

    async def stream(
        self,
        *,
        system: str,
        context: str,
        messages: Sequence[LLMMessage],
        tools: Sequence[ToolSpec],
    ) -> AsyncIterator[StreamItem]:
        pending: dict[int, _PendingCall] = {}
        usage: Usage | None = None
        try:
            async with self.http.stream(
                "POST",
                GROQ_CHAT_URL,
                headers=self._headers,
                json=self._body(system, context, messages, tools),
            ) as response:
                if not response.is_success:
                    raise await _failure(response)
                async for chunk in _chunks(response):
                    usage = _usage(chunk) or usage
                    for choice in chunk.get("choices") or []:
                        delta = choice.get("delta") or {}
                        if delta.get("content"):
                            yield TextDelta(delta["content"])
                        for position, part in enumerate(delta.get("tool_calls") or []):
                            index = part.get("index", position)
                            pending.setdefault(index, _PendingCall()).merge(part)
        except TRANSPORT_TIMEOUTS as exc:
            raise LLMError("Language model timed out.", status=TIMEOUT_STATUS) from exc
        except TRANSPORT_ERRORS as exc:
            raise LLMError("Language model connection failed.") from exc
        for index in sorted(pending):
            yield pending[index].finish()
        if usage is not None:
            yield usage

    async def close(self) -> None:
        await self.http.aclose()
