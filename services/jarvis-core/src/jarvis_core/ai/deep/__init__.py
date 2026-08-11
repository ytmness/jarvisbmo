"""Deep reasoning backends — Fake for Stage 1; thin Cursor adapter optional."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from jarvis_ai_contracts.deep_reasoning import (
    BoundedDeepContext,
    DeepReasoningEvent,
    DeepReasoningEventType,
)
from jarvis_ai_contracts.delegation import (
    DeepTaskResult,
    DelegatedTask,
    DelegatedTaskStatus,
)


@dataclass
class FakeDeepReasoningBackend:
    """Completes DelegatedTask asynchronously without Cursor/network."""

    kind: str = "fake_deep"
    delay_s: float = 0.01
    result_text: str = "Análisis fake: posible race en acceso concurrente al estado compartido."
    _cancelled: set[str] = field(default_factory=set)
    # No broker / filesystem / windows.

    async def start_task(
        self,
        task: DelegatedTask,
        *,
        context: BoundedDeepContext,
    ) -> AsyncIterator[DeepReasoningEvent]:
        yield DeepReasoningEvent(
            type=DeepReasoningEventType.TASK_STARTED,
            task_id=task.task_id,
            session_id=task.session_id,
            payload={"included": list(context.included), "kind": self.kind},
        )
        await asyncio.sleep(self.delay_s)
        if task.task_id in self._cancelled:
            result = DeepTaskResult(
                task_id=task.task_id,
                session_id=task.session_id,
                status=DelegatedTaskStatus.CANCELLED,
                speak_text="Cancelé el análisis.",
                response_text="cancelled",
            )
            yield DeepReasoningEvent(
                type=DeepReasoningEventType.TASK_CANCELLED,
                task_id=task.task_id,
                session_id=task.session_id,
                result=result,
            )
            return
        speak = self.result_text
        result = DeepTaskResult(
            task_id=task.task_id,
            session_id=task.session_id,
            status=DelegatedTaskStatus.COMPLETED,
            speak_text=speak,
            response_text=speak,
            payload={"prompt_summary": task.prompt_summary, "context_included": list(context.included)},
        )
        yield DeepReasoningEvent(
            type=DeepReasoningEventType.TASK_COMPLETED,
            task_id=task.task_id,
            session_id=task.session_id,
            result=result,
            payload={"speak_text": speak},
        )

    async def cancel(self, task_id: str) -> None:
        self._cancelled.add(task_id)


@dataclass
class AiOrchestratorDeepAdapter:
    """Optional production wrapper — Stage 1 tests use FakeDeepReasoningBackend."""

    orchestrator: Any
    kind: str = "cursor_deep"
    _cancelled: set[str] = field(default_factory=set)

    async def start_task(
        self,
        task: DelegatedTask,
        *,
        context: BoundedDeepContext,
    ) -> AsyncIterator[DeepReasoningEvent]:
        yield DeepReasoningEvent(
            type=DeepReasoningEventType.TASK_STARTED,
            task_id=task.task_id,
            session_id=task.session_id,
            payload={"kind": self.kind, "included": list(context.included)},
        )
        if task.task_id in self._cancelled:
            yield DeepReasoningEvent(
                type=DeepReasoningEventType.TASK_CANCELLED,
                task_id=task.task_id,
                session_id=task.session_id,
                result=DeepTaskResult(
                    task_id=task.task_id,
                    session_id=task.session_id,
                    status=DelegatedTaskStatus.CANCELLED,
                ),
            )
            return
        # Caller supplies session state_machine via task payload convention in Stage 2+.
        # Stage 1 keeps this adapter unused in offline tests.
        yield DeepReasoningEvent(
            type=DeepReasoningEventType.TASK_FAILED,
            task_id=task.task_id,
            session_id=task.session_id,
            result=DeepTaskResult(
                task_id=task.task_id,
                session_id=task.session_id,
                status=DelegatedTaskStatus.FAILED,
                error_code="DEEP_ADAPTER_REQUIRES_SESSION_HOOK",
                speak_text="No pude completar el análisis profundo.",
            ),
            payload={"error_code": "DEEP_ADAPTER_REQUIRES_SESSION_HOOK"},
        )

    async def cancel(self, task_id: str) -> None:
        self._cancelled.add(task_id)


def build_deep_backend(*, fake: bool = True, orchestrator: Any | None = None) -> Any:
    if fake or orchestrator is None:
        return FakeDeepReasoningBackend()
    return AiOrchestratorDeepAdapter(orchestrator=orchestrator)
