import asyncio
import contextlib
import json
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any, Protocol

from fastapi.responses import StreamingResponse

logger = logging.getLogger("twiggy.sse")

PING = ": ping\n\n"
SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"}

Emit = Callable[[str, dict[str, Any]], Awaitable[None]]
Producer = Callable[[Emit], Awaitable[None]]


class DisconnectAware(Protocol):
    async def is_disconnected(self) -> bool: ...


def format_event(name: str, data: dict[str, Any]) -> str:
    return f"event: {name}\ndata: {json.dumps(data, default=str, separators=(',', ':'))}\n\n"


async def event_stream(
    request: DisconnectAware, producer: Producer, ping_seconds: float
) -> AsyncIterator[str]:
    queue: asyncio.Queue[str | None] = asyncio.Queue()

    async def emit(name: str, data: dict[str, Any]) -> None:
        await queue.put(format_event(name, data))

    async def run() -> None:
        try:
            await producer(emit)
        except Exception:
            logger.exception("stream_failed")
            await emit("error", {"code": "INTERNAL_ERROR", "message": "The stream failed."})
            await emit("done", {})
        finally:
            await queue.put(None)

    task = asyncio.create_task(run())
    try:
        while True:
            if await request.is_disconnected():
                return
            try:
                item = await asyncio.wait_for(queue.get(), timeout=ping_seconds)
            except TimeoutError:
                yield PING
                continue
            if item is None:
                return
            yield item
    finally:
        if not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


def sse_response(
    request: DisconnectAware, producer: Producer, ping_seconds: float
) -> StreamingResponse:
    return StreamingResponse(
        event_stream(request, producer, ping_seconds),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )
