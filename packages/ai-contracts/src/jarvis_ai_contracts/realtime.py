"""Realtime conversation backend Protocol — vendor-neutral (no Gemini coupling)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from jarvis_ai_contracts.tool_intent import ToolIntentProposal


class ConversationBackendKind(StrEnum):
    CURRENT = "current"
    FAKE_REALTIME = "fake_realtime"
    # Reserved for Stage 2 — loader must reject until implemented.
    GEMINI_LIVE = "gemini_live"


class RealtimeEventType(StrEnum):
    SESSION_STARTED = "session.started"
    USER_TRANSCRIPT = "user.transcript"
    ASSISTANT_TEXT = "assistant.text"
    ASSISTANT_AUDIO_CHUNK = "assistant.audio_chunk"
    RESPONSE_CHUNK = "response.chunk"
    TOOL_INTENT_PROPOSED = "tool.intent_proposed"
    TURN_COMPLETE = "turn.complete"
    INTERRUPTED = "interrupted"
    SESSION_CLOSED = "session.closed"
    SESSION_ERROR = "session.error"
    USAGE = "usage"


class RealtimeConversationEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: RealtimeEventType
    session_id: str
    payload: dict[str, Any] = Field(default_factory=dict)
    tool_intent: ToolIntentProposal | None = None


class BoundedRealtimeContext(BaseModel):
    """Small projection for realtime backends — never full graph/memory/catalog."""

    model_config = ConfigDict(extra="forbid")

    session_id: str
    identity_block: str = ""
    soul_block: str = ""
    user_block: str = ""
    response_style_block: str = ""
    recent_turns: list[tuple[str, str]] = Field(default_factory=list)
    active_referent_block: str = ""
    active_plane: str | None = None
    active_task_summary: str | None = None
    capability_summary: str = ""
    included: list[str] = Field(default_factory=list)


@runtime_checkable
class RealtimeConversationBackend(Protocol):
    kind: str

    async def start_session(
        self,
        *,
        session_id: str,
        context: BoundedRealtimeContext,
    ) -> dict[str, Any]: ...

    async def send_audio_chunk(self, pcm: bytes, *, sample_rate_hz: int) -> None: ...

    async def send_text(self, text: str) -> None: ...

    def receive_events(self) -> AsyncIterator[RealtimeConversationEvent]: ...

    async def send_tool_result(self, *, call_id: str, result: dict[str, Any]) -> None: ...

    async def interrupt(self) -> None: ...

    async def close_session(self) -> None: ...
