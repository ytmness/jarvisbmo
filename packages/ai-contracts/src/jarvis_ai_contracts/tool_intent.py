"""Provider-neutral tool intent proposals (realtime backends propose only)."""

from __future__ import annotations

import secrets
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_tool_intent_id() -> str:
    return f"tip_{secrets.token_urlsafe(12)}"


class ToolIntentProposal(BaseModel):
    """Realtime/deep backends may propose; Core + Policy + Broker execute."""

    model_config = ConfigDict(extra="forbid")

    proposal_id: str = Field(default_factory=new_tool_intent_id)
    session_id: str
    call_id: str
    tool_id: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    source_backend: str = "unknown"
    reason: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
