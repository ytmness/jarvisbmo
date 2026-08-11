"""Deep reasoning backend Protocol — Cursor is the production impl; Fake for Stage 1."""

from __future__ import annotations

from collections.abc import AsyncIterator
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from jarvis_ai_contracts.delegation import DelegatedTask, DeepTaskResult


class DeepReasoningEventType(StrEnum):
    TASK_STARTED = "task.started"
    TASK_PROGRESS = "task.progress"
    TASK_COMPLETED = "task.completed"
    TASK_FAILED = "task.failed"
    TASK_CANCELLED = "task.cancelled"


class DeepReasoningEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: DeepReasoningEventType
    task_id: str
    session_id: str
    payload: dict[str, Any] = Field(default_factory=dict)
    result: DeepTaskResult | None = None


class BoundedDeepContext(BaseModel):
    """Specialized projection for deep backends — selective packs only."""

    model_config = ConfigDict(extra="forbid")

    session_id: str
    identity_block: str = ""
    task_prompt: str = ""
    response_style_hint: str = ""
    memory_pack_present: bool = False
    graph_pack_present: bool = False
    web_pack_present: bool = False
    visual_pack_present: bool = False
    capability_summary: str = ""
    included: list[str] = Field(default_factory=list)
    # Opaque pack objects stay in Core; deep adapter receives them separately.
    notes: list[str] = Field(default_factory=list)


@runtime_checkable
class DeepReasoningBackend(Protocol):
    kind: str

    async def start_task(
        self,
        task: DelegatedTask,
        *,
        context: BoundedDeepContext,
    ) -> AsyncIterator[DeepReasoningEvent]: ...

    async def cancel(self, task_id: str) -> None: ...
