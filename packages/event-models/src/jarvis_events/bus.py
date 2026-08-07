from __future__ import annotations

import asyncio
from collections import defaultdict
from collections.abc import Awaitable, Callable
from typing import Protocol

from jarvis_contracts.models import EventEnvelope

Handler = Callable[[EventEnvelope], Awaitable[None] | None]


class EventBus(Protocol):
    async def publish(self, event: EventEnvelope) -> None: ...

    def subscribe(self, event_type: str | None, handler: Handler) -> None: ...

    def history(self, *, session_id: str | None = None, limit: int = 100) -> list[EventEnvelope]: ...


class InMemoryEventBus:
    def __init__(self) -> None:
        self._handlers: dict[str | None, list[Handler]] = defaultdict(list)
        self._history: list[EventEnvelope] = []
        self._lock = asyncio.Lock()

    async def publish(self, event: EventEnvelope) -> None:
        async with self._lock:
            self._history.append(event)
        handlers = list(self._handlers.get(event.event_type, [])) + list(self._handlers.get(None, []))
        for handler in handlers:
            result = handler(event)
            if asyncio.iscoroutine(result):
                await result

    def subscribe(self, event_type: str | None, handler: Handler) -> None:
        self._handlers[event_type].append(handler)

    def history(self, *, session_id: str | None = None, limit: int = 100) -> list[EventEnvelope]:
        items = self._history
        if session_id is not None:
            items = [e for e in items if e.session_id == session_id]
        return items[-limit:]
