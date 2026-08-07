from __future__ import annotations

from datetime import datetime, timedelta, timezone
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from jarvis_contracts.ids import new_id


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class MemoryNoteType(StrEnum):
    PROJECT = "project"
    DECISION = "decision"
    PROCEDURE = "procedure"
    IDEA = "idea"
    SUMMARY = "summary"
    REFERENCE = "reference"


class MemorySource(StrEnum):
    USER_EXPLICIT = "user_explicit"
    JARVIS_SUMMARY = "jarvis_summary"
    MANUAL = "manual"
    IMPORTED = "imported"


class MemorySensitivity(StrEnum):
    NORMAL = "normal"
    PRIVATE = "private"
    RESTRICTED = "restricted"


class MemoryOperation(StrEnum):
    CREATE_NOTE = "create_note"
    APPEND_MANAGED_SECTION = "append_managed_section"


class VerificationStatus(StrEnum):
    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    FAILED = "failed"


class MemoryNoteRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note_id: str
    relative_path: str
    note_type: MemoryNoteType | str | None = None
    title: str = ""
    sensitivity: MemorySensitivity = MemorySensitivity.NORMAL
    created_at: datetime | None = None
    updated_at: datetime | None = None
    content_hash: str = ""
    source: MemorySource | str = MemorySource.MANUAL
    tags: list[str] = Field(default_factory=list)


class MemorySearchQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=200)
    scopes: list[str] = Field(default_factory=list)
    note_types: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    max_results: int = Field(default=10, ge=1, le=50)
    max_snippet_chars: int = Field(default=400, ge=40, le=2000)
    sensitivity_ceiling: MemorySensitivity = MemorySensitivity.NORMAL
    request_id: str | None = None
    session_id: str | None = None


class MemorySearchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: MemoryNoteRef
    heading: str | None = None
    snippet: str = ""
    relevance: float = 0.0
    match_type: Literal["metadata", "title", "tags", "fulltext"] = "fulltext"
    source_path: str = ""
    content_hash: str = ""


class MemoryProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proposal_id: str = Field(default_factory=lambda: new_id("mpr"))
    operation: MemoryOperation
    target_note_id: str | None = None
    proposed_title: str = ""
    proposed_content: str = ""
    reason: str = ""
    source_request: str | None = None
    candidate_folder: str = "Decisions"
    relative_path: str | None = None
    note_type: MemoryNoteType = MemoryNoteType.DECISION
    sensitivity: MemorySensitivity = MemorySensitivity.NORMAL
    source: MemorySource = MemorySource.USER_EXPLICIT
    managed_block_id: str | None = None
    expected_current_hash: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    expires_at: datetime = Field(default_factory=lambda: utc_now() + timedelta(minutes=15))
    preview: str = ""


class MemoryCommitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proposal_id: str


class MemoryCommitResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: MemoryNoteRef
    previous_hash: str | None = None
    resulting_hash: str
    verification: VerificationStatus = VerificationStatus.VERIFIED
    action_id: str
    undo_available: bool = False
    details: dict[str, Any] = Field(default_factory=dict)


class ContextSnippet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note_id: str
    relative_path: str
    heading: str | None = None
    snippet: str
    sensitivity: MemorySensitivity = MemorySensitivity.NORMAL
    content_hash: str = ""


class ContextPack(BaseModel):
    model_config = ConfigDict(extra="forbid")

    context_pack_id: str = Field(default_factory=lambda: new_id("ctx"))
    request_id: str | None = None
    snippets: list[ContextSnippet] = Field(default_factory=list)
    note_ids: list[str] = Field(default_factory=list)
    sensitivity_max: MemorySensitivity = MemorySensitivity.NORMAL
    total_chars: int = 0
    truncated: bool = False
    redactions: int = 0
    created_at: datetime = Field(default_factory=utc_now)
    expires_at: datetime = Field(default_factory=lambda: utc_now() + timedelta(minutes=10))
