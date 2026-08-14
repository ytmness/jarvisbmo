"""Realtime conversation backend implementations (Stage 2A — Gemini Live text opt-in)."""

from __future__ import annotations

import asyncio
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from jarvis_ai_contracts.realtime import (
    BoundedRealtimeContext,
    ConversationBackendKind,
    RealtimeConversationEvent,
    RealtimeEventType,
)
from jarvis_ai_contracts.tool_intent import ToolIntentProposal
from jarvis_contracts.ids import new_id

SubmitToolIntent = Callable[[ToolIntentProposal], Awaitable[dict[str, Any]] | dict[str, Any]]

_VOLUME_RE = re.compile(
    r"\b(?:(?:pon|ajusta)\s+(?:el\s+)?volumen(?:\s+al|\s+a)?\s*|volumen(?:\s+al|\s+a)\s*)(\d{1,3})\s*%?",
    re.I,
)
# Phrase NOT matched by IntentRouter volume rules — exercises ToolIntent → Broker path.
_SOFT_VOLUME_INTENT_RE = re.compile(
    r"\b(?:puedes\s+)?(?:dejar|poner)\s+(?:el\s+)?audio\s+(?:en|al)\s+(\d{1,3})\b",
    re.I,
)


@dataclass
class FakeRealtimeConversationBackend:
    """Scriptable offline realtime backend — emits real event shapes."""

    kind: str = ConversationBackendKind.FAKE_REALTIME.value
    auto_tool_from_volume: bool = True
    canned_reply: str | None = None
    _session_id: str | None = None
    _context: BoundedRealtimeContext | None = None
    _queue: asyncio.Queue[RealtimeConversationEvent | None] = field(default_factory=asyncio.Queue)
    _closed: bool = False
    _pending_text: str | None = None
    # Intentionally NO broker / windows / browser handles.

    async def start_session(
        self,
        *,
        session_id: str,
        context: BoundedRealtimeContext,
    ) -> dict[str, Any]:
        self._session_id = session_id
        self._context = context
        self._closed = False
        await self._queue.put(
            RealtimeConversationEvent(
                type=RealtimeEventType.SESSION_STARTED,
                session_id=session_id,
                payload={"kind": self.kind, "included": list(context.included)},
            )
        )
        return {"status": "started", "session_id": session_id, "kind": self.kind}

    async def send_audio_chunk(self, pcm: bytes, *, sample_rate_hz: int) -> None:
        # Stage 1 fake ignores PCM; transcript arrives via send_text.
        _ = pcm, sample_rate_hz

    async def send_text(self, text: str) -> None:
        assert self._session_id is not None
        sid = self._session_id
        cleaned = " ".join((text or "").split()).strip()
        await self._queue.put(
            RealtimeConversationEvent(
                type=RealtimeEventType.USER_TRANSCRIPT,
                session_id=sid,
                payload={"text": cleaned, "final": True},
            )
        )
        # Optional tool intent proposal (never executes).
        m = None
        if self.auto_tool_from_volume:
            m = _VOLUME_RE.search(cleaned) or _SOFT_VOLUME_INTENT_RE.search(cleaned)
        if m:
            level = max(0, min(100, int(m.group(1))))
            call_id = new_id("call")
            proposal = ToolIntentProposal(
                session_id=sid,
                call_id=call_id,
                tool_id="audio.volume.set",
                arguments={"level": level},
                source_backend=self.kind,
                reason="fake_volume_parse",
            )
            await self._queue.put(
                RealtimeConversationEvent(
                    type=RealtimeEventType.TOOL_INTENT_PROPOSED,
                    session_id=sid,
                    payload={"call_id": call_id, "tool_id": proposal.tool_id},
                    tool_intent=proposal,
                )
            )
            reply = f"Propongo volumen al {level}."
        else:
            reply = self.canned_reply or self._default_reply(cleaned)
        await self._queue.put(
            RealtimeConversationEvent(
                type=RealtimeEventType.ASSISTANT_TEXT,
                session_id=sid,
                payload={"text": reply},
            )
        )
        await self._queue.put(
            RealtimeConversationEvent(
                type=RealtimeEventType.RESPONSE_CHUNK,
                session_id=sid,
                payload={"text": reply, "final": True},
            )
        )
        await self._queue.put(
            RealtimeConversationEvent(
                type=RealtimeEventType.TURN_COMPLETE,
                session_id=sid,
                payload={"speak_text": reply},
            )
        )

    def _default_reply(self, text: str) -> str:
        low = text.lower()
        if any(g in low for g in ("hola", "qué onda", "que onda", "cómo estás", "como estas")):
            name = "Jarvis"
            if self._context and self._context.identity_block:
                # Keep identity from projection, not backend hardcode.
                name = "Jarvis"
            _ = name
            return "Bien, aquí estoy. ¿En qué te ayudo?"
        return "Entendido."

    async def receive_events(self) -> AsyncIterator[RealtimeConversationEvent]:
        while True:
            item = await self._queue.get()
            if item is None:
                break
            yield item

    async def send_tool_result(self, *, call_id: str, result: dict[str, Any]) -> None:
        assert self._session_id is not None
        await self._queue.put(
            RealtimeConversationEvent(
                type=RealtimeEventType.RESPONSE_CHUNK,
                session_id=self._session_id,
                payload={"tool_result_call_id": call_id, "result_status": result.get("status")},
            )
        )

    async def interrupt(self) -> None:
        if self._session_id is None:
            return
        await self._queue.put(
            RealtimeConversationEvent(
                type=RealtimeEventType.INTERRUPTED,
                session_id=self._session_id,
                payload={"reason": "client_interrupt"},
            )
        )

    async def close_session(self) -> None:
        if self._session_id and not self._closed:
            await self._queue.put(
                RealtimeConversationEvent(
                    type=RealtimeEventType.SESSION_CLOSED,
                    session_id=self._session_id,
                    payload={},
                )
            )
        self._closed = True
        await self._queue.put(None)


@dataclass
class CurrentTextSpeechBackend:
    """Adapts existing text→AI/TTS path to RealtimeConversationBackend Protocol."""

    kind: str = ConversationBackendKind.CURRENT.value
    ai_ask: Any | None = None
    persona_reply: str | None = None
    _session_id: str | None = None
    _context: BoundedRealtimeContext | None = None
    _queue: asyncio.Queue[RealtimeConversationEvent | None] = field(default_factory=asyncio.Queue)
    _closed: bool = False

    async def start_session(
        self,
        *,
        session_id: str,
        context: BoundedRealtimeContext,
    ) -> dict[str, Any]:
        self._session_id = session_id
        self._context = context
        self._closed = False
        await self._queue.put(
            RealtimeConversationEvent(
                type=RealtimeEventType.SESSION_STARTED,
                session_id=session_id,
                payload={"kind": self.kind, "included": list(context.included)},
            )
        )
        return {"status": "started", "session_id": session_id, "kind": self.kind}

    async def send_audio_chunk(self, pcm: bytes, *, sample_rate_hz: int) -> None:
        _ = pcm, sample_rate_hz

    async def send_text(self, text: str) -> None:
        assert self._session_id is not None
        sid = self._session_id
        cleaned = " ".join((text or "").split()).strip()
        await self._queue.put(
            RealtimeConversationEvent(
                type=RealtimeEventType.USER_TRANSCRIPT,
                session_id=sid,
                payload={"text": cleaned, "final": True},
            )
        )
        reply = self.persona_reply or "Entendido."
        ai_payload: dict[str, Any] = {}
        if self.ai_ask is not None:
            try:
                ai_payload = await self.ai_ask(cleaned) or {}
                reply = (
                    ai_payload.get("speak_text")
                    or ai_payload.get("response_text")
                    or reply
                )
            except Exception as exc:
                await self._queue.put(
                    RealtimeConversationEvent(
                        type=RealtimeEventType.SESSION_ERROR,
                        session_id=sid,
                        payload={"error": type(exc).__name__},
                    )
                )
                reply = "No pude completarlo."
        await self._queue.put(
            RealtimeConversationEvent(
                type=RealtimeEventType.ASSISTANT_TEXT,
                session_id=sid,
                payload={"text": reply, "ai": {k: ai_payload.get(k) for k in ("status", "profile_id") if k in ai_payload}},
            )
        )
        await self._queue.put(
            RealtimeConversationEvent(
                type=RealtimeEventType.TURN_COMPLETE,
                session_id=sid,
                payload={"speak_text": reply, "ai": ai_payload},
            )
        )

    async def receive_events(self) -> AsyncIterator[RealtimeConversationEvent]:
        while True:
            item = await self._queue.get()
            if item is None:
                break
            yield item

    async def send_tool_result(self, *, call_id: str, result: dict[str, Any]) -> None:
        _ = call_id, result

    async def interrupt(self) -> None:
        if self._session_id is None:
            return
        await self._queue.put(
            RealtimeConversationEvent(
                type=RealtimeEventType.INTERRUPTED,
                session_id=self._session_id,
                payload={"reason": "client_interrupt"},
            )
        )

    async def close_session(self) -> None:
        if self._session_id and not self._closed:
            await self._queue.put(
                RealtimeConversationEvent(
                    type=RealtimeEventType.SESSION_CLOSED,
                    session_id=self._session_id,
                    payload={},
                )
            )
        self._closed = True
        await self._queue.put(None)


def build_realtime_backend(
    kind: ConversationBackendKind | str,
    *,
    ai_ask: Any | None = None,
    live_session_factory: Any | None = None,
    environment: Any | None = None,
) -> FakeRealtimeConversationBackend | CurrentTextSpeechBackend | Any:
    raw = kind.value if isinstance(kind, ConversationBackendKind) else str(kind)
    if raw == ConversationBackendKind.FAKE_REALTIME.value:
        return FakeRealtimeConversationBackend()
    if raw == ConversationBackendKind.GEMINI_LIVE.value:
        from jarvis_core.ai.realtime.gemini_live import GeminiRealtimeConversationBackend

        return GeminiRealtimeConversationBackend.from_env(
            live_session_factory=live_session_factory,
            environment=environment,
        )
    return CurrentTextSpeechBackend(ai_ask=ai_ask)
