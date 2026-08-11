"""Vendor-neutral high-level task routing (Stage 1 multi-model)."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class TaskRouteKind(StrEnum):
    DETERMINISTIC = "DETERMINISTIC"
    REALTIME_CONVERSATION = "REALTIME_CONVERSATION"
    DEEP_REASONING = "DEEP_REASONING"


class TaskComplexity(StrEnum):
    LOCAL = "LOCAL"
    FAST = "FAST"
    NORMAL = "NORMAL"
    DEEP = "DEEP"


class TaskRoute(BaseModel):
    """High-level route after IntentRouter — not a provider model id."""

    model_config = ConfigDict(extra="forbid")

    route_kind: TaskRouteKind
    complexity: TaskComplexity
    reason: str = "ok"
    required_context: list[str] = Field(default_factory=list)
    active_plane: str | None = None
    profile_hint: str | None = None
