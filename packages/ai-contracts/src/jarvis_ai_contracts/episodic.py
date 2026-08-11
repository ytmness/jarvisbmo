"""Episodic journal + memory consolidator contracts (proposal-only)."""

from __future__ import annotations

import secrets
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_episodic_id() -> str:
    return f"epj_{secrets.token_urlsafe(10)}"


class EpisodicEventKind(StrEnum):
    ALIAS_CORRECTION = "alias_correction"
    REPEATED_APP = "repeated_app"
    WORKFLOW_FAILURE = "workflow_failure"
    PREFERENCE_HINT = "preference_hint"
    PROJECT_SESSION = "project_session"
    OTHER = "other"


class EpisodicEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(default_factory=new_episodic_id)
    session_id: str | None = None
    kind: EpisodicEventKind = EpisodicEventKind.OTHER
    summary: str
    evidence_refs: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)
    expires_at: datetime | None = None


class ConsolidationAction(StrEnum):
    ADD = "ADD"
    UPDATE = "UPDATE"
    MERGE = "MERGE"
    IGNORE = "IGNORE"


class ConsolidationProposal(BaseModel):
    """Not a durable write — Core maps this to MemoryProposal when authorized."""

    model_config = ConfigDict(extra="forbid")

    action: ConsolidationAction
    summary: str
    target_hint: str | None = None
    source_event_ids: list[str] = Field(default_factory=list)
    payload: dict[str, Any] = Field(default_factory=dict)


@runtime_checkable
class EpisodicJournal(Protocol):
    async def append(self, event: EpisodicEvent) -> EpisodicEvent: ...

    async def list_recent(self, *, limit: int = 50) -> list[EpisodicEvent]: ...


@runtime_checkable
class MemoryConsolidator(Protocol):
    async def consolidate(
        self,
        events: list[EpisodicEvent],
        *,
        existing_memory_summaries: list[str] | None = None,
    ) -> list[ConsolidationProposal]: ...
