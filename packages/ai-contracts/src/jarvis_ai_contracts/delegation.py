"""Delegated deep-task state machine contracts."""

from __future__ import annotations

import secrets
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from jarvis_ai_contracts.task_routing import TaskComplexity


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_task_id() -> str:
    return f"dtk_{secrets.token_urlsafe(10)}"


class DelegatedTaskStatus(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    WAITING_USER = "WAITING_USER"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class DelegatedTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: str = Field(default_factory=new_task_id)
    session_id: str
    task_kind: str = "DEVELOPER_ANALYSIS"
    complexity: TaskComplexity = TaskComplexity.DEEP
    status: DelegatedTaskStatus = DelegatedTaskStatus.QUEUED
    profile_id: str | None = None
    prompt_summary: str = ""
    prompt: str = ""
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    error_code: str | None = None
    result_summary: str | None = None

    def touch(self, *, status: DelegatedTaskStatus | None = None) -> None:
        if status is not None:
            self.status = status
        self.updated_at = utc_now()


class DeepTaskResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: str
    session_id: str
    status: DelegatedTaskStatus
    speak_text: str = ""
    response_text: str = ""
    payload: dict[str, Any] = Field(default_factory=dict)
    error_code: str | None = None
    completed_at: datetime = Field(default_factory=utc_now)
