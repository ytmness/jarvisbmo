from __future__ import annotations

import secrets
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_proposal_id() -> str:
    return f"prp_{secrets.token_urlsafe(12)}"


class ProviderEventType(StrEnum):
    RUN_STARTED = "ai.run.started"
    RESPONSE_DELTA = "ai.response.delta"
    RESPONSE_COMPLETED = "ai.response.completed"
    TOOL_PROPOSED = "ai.tool.proposed"
    TOOL_RESULT = "ai.tool.result"
    USAGE_UPDATED = "ai.usage.updated"
    RUN_CANCELLED = "ai.run.cancelled"
    RUN_FAILED = "ai.run.failed"
    RUN_TIMEOUT = "ai.run.timeout"
    PROVIDER_UNAVAILABLE = "ai.provider.unavailable"
    MODEL_CHANGED = "ai.model.changed"
    THINKING_SIGNAL = "ai.thinking.signal"


class ModelSelectionMode(StrEnum):
    MANUAL = "manual"
    AUTO = "auto"


class OptimizeFor(StrEnum):
    COST = "cost"
    BALANCED = "balanced"
    SPEED = "speed"
    INTELLIGENCE = "intelligence"


class TimeoutPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_create_timeout_ms: int = Field(default=30_000, ge=100, le=300_000)
    first_token_timeout_ms: int = Field(default=45_000, ge=100, le=300_000)
    run_timeout_ms: int = Field(default=180_000, ge=1000, le=900_000)
    tool_roundtrip_timeout_ms: int = Field(default=30_000, ge=100, le=300_000)
    cancel_timeout_ms: int = Field(default=10_000, ge=100, le=60_000)


class ModelSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: ModelSelectionMode = ModelSelectionMode.MANUAL
    model_id: str = "composer-2.5"
    optimize_for: OptimizeFor | None = None
    params: list[dict[str, str]] = Field(default_factory=list)

    def to_sdk_payload(self) -> dict[str, Any]:
        if self.mode == ModelSelectionMode.AUTO:
            return {
                "id": "auto-smart",
                "params": [{"id": "optimize_for", "value": (self.optimize_for or OptimizeFor.COST).value}],
            }
        payload: dict[str, Any] = {"id": self.model_id}
        if self.params:
            payload["params"] = self.params
        return payload


class ModelCatalogEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_id: str
    display_name: str
    available: bool = True
    parameters: list[dict[str, Any]] = Field(default_factory=list)
    variants: list[dict[str, Any]] = Field(default_factory=list)
    aliases: list[str] = Field(default_factory=list)
    fetched_at: datetime = Field(default_factory=utc_now)


class AgentProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile_id: str
    display_name: str
    purpose: str
    runtime: Literal["local"] = "local"
    workspace_relpath: str
    model_policy: ModelSelection = Field(default_factory=ModelSelection)
    tool_allowlist: list[str] = Field(default_factory=list)
    tool_denylist: list[str] = Field(default_factory=list)
    context_policy: Literal["explicit_only"] = "explicit_only"
    persistence_policy: Literal["ephemeral_metrics"] = "ephemeral_metrics"
    timeout_policy: TimeoutPolicy = Field(default_factory=TimeoutPolicy)
    max_turns: int = Field(default=8, ge=1, le=50)
    max_tool_calls: int = Field(default=5, ge=0, le=50)
    allow_subagents: bool = False
    allow_network: bool = False
    allow_shell: bool = False
    allow_file_read: bool = False
    allow_file_write: bool = False
    # 0 disables the cap: the whole answer is spoken.
    tts_max_chars: int = Field(default=0, ge=0, le=10_000)
    max_runs_per_session: int = Field(default=20, ge=1, le=200)
    # Optional identity / style block prepended to the user prompt.
    instructions: str | None = None


class ToolProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proposal_id: str = Field(default_factory=new_proposal_id)
    provider: Literal["cursor"] = "cursor"
    provider_run_id: str
    profile_id: str
    tool_id: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)
    correlation_id: str
    reason: str | None = None
    session_id: str | None = None
    execution_id: str | None = None


class ProviderUsage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    total_tokens: int = 0
    reasoning_tokens: int | None = None
    cost: Literal["unknown"] | float = "unknown"
    model_id: str | None = None


class ProviderEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_type: ProviderEventType
    session_id: str
    execution_id: str
    correlation_id: str | None = None
    provider_agent_id: str | None = None
    provider_run_id: str | None = None
    provider_request_id: str | None = None
    profile_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    occurred_at: datetime = Field(default_factory=utc_now)
