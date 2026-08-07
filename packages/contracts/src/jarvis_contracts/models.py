from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from jarvis_contracts.enums import PolicyVerdict, Requester, RiskLevel, ToolResultStatus
from jarvis_contracts.ids import new_id

CONTRACT_VERSION = "1.0.0"
ENVELOPE_VERSION = "1.0.0"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ConfirmationBinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirmation_id: str
    argument_hash: str


class ToolRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contract_version: str = CONTRACT_VERSION
    request_id: str = Field(default_factory=lambda: new_id("req"))
    session_id: str
    tool_id: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    expected_risk: RiskLevel
    requester: Requester
    created_at: datetime = Field(default_factory=utc_now)
    idempotency_key: str | None = None
    confirmation: ConfirmationBinding | None = None
    deadline_ms: int = 30_000
    dry_run: bool = False
    action_id: str = Field(default_factory=lambda: new_id("act"))
    correlation_id: str | None = None


class ToolResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str
    action_id: str
    tool_id: str
    status: ToolResultStatus
    started_at: datetime
    finished_at: datetime
    result: dict[str, Any] | None = None
    error_code: str | None = None
    error_message: str | None = None
    retryable: bool = False
    confirmation_id: str | None = None
    challenge: str | None = None
    expires_at: datetime | None = None
    policy_rule_id: str | None = None
    policy_reason: str | None = None


class PolicyDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: PolicyVerdict
    risk_level: RiskLevel
    rule_id: str
    reason: str
    requires_confirmation: bool = False
    confirmation_ttl_seconds: int | None = None
    allowed_capabilities: list[str] = Field(default_factory=list)
    denied_capabilities: list[str] = Field(default_factory=list)
    challenge: str | None = None
    base_tool_risk: RiskLevel | None = None
    manifest_risk: RiskLevel | None = None
    effective_risk: RiskLevel | None = None
    manifest_id: str | None = None
    manifest_version: int | None = None


class EventEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    envelope_version: str = ENVELOPE_VERSION
    event_type: str
    event_id: str = Field(default_factory=lambda: new_id("evt"))
    session_id: str | None = None
    correlation_id: str | None = None
    causation_id: str | None = None
    occurred_at: datetime = Field(default_factory=utc_now)
    source: Literal[
        "core",
        "policy",
        "broker",
        "state_machine",
        "adapter",
        "api",
        "persistence",
        "cli",
    ]
    payload: dict[str, Any] = Field(default_factory=dict)
