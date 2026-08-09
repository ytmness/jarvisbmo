"""Phase 11 learned-skill contracts — declarative data only, never executable code."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from jarvis_contracts.enums import RiskLevel


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class TeachSessionState(StrEnum):
    CREATED = "CREATED"
    LISTENING = "LISTENING"
    BUILDING = "BUILDING"
    PREVIEW = "PREVIEW"
    WAITING_CONFIRMATION = "WAITING_CONFIRMATION"
    SAVED = "SAVED"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"


class SkillMatchKind(StrEnum):
    EXACT = "EXACT"
    HIGH_CONFIDENCE = "HIGH_CONFIDENCE"
    AMBIGUOUS = "AMBIGUOUS"
    NO_MATCH = "NO_MATCH"


class LearningIntent(StrEnum):
    MEMORY_FACT = "MEMORY_FACT"
    BEHAVIOR_ALIAS = "BEHAVIOR_ALIAS"
    APPLICATION_ENROLLMENT = "APPLICATION_ENROLLMENT"
    SKILL_CREATE = "SKILL_CREATE"
    SKILL_MODIFY = "SKILL_MODIFY"
    SKILL_DELETE = "SKILL_DELETE"
    PERSONA_PREFERENCE = "PERSONA_PREFERENCE"
    IMPROVEMENT_SUGGESTION = "IMPROVEMENT_SUGGESTION"
    CORRECTION = "CORRECTION"
    TEACH_COMMAND = "TEACH_COMMAND"
    INSPECT_SKILLS = "INSPECT_SKILLS"
    DRY_RUN = "DRY_RUN"
    NOT_LEARNING = "NOT_LEARNING"


class LearningAuthority(StrEnum):
    LOCAL_USER_EXPLICIT = "LOCAL_USER_EXPLICIT"


class SkillStatus(StrEnum):
    ENABLED = "enabled"
    DISABLED = "disabled"
    INVALID = "invalid"


class ParameterType(StrEnum):
    STRING_ENUM = "string_enum"
    INTEGER_BOUNDED = "integer_bounded"
    PERCENTAGE = "percentage"
    APPLICATION_ID = "registered_application_id"
    WINDOW_REF = "registered_window_ref"
    URL = "validated_url"


class SkillParameter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    param_type: ParameterType
    required: bool = False
    enum_values: list[str] = Field(default_factory=list)
    min_value: int | None = None
    max_value: int | None = None
    default: Any = None


class SkillStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool: str
    args: dict[str, Any] = Field(default_factory=dict)

    @field_validator("tool")
    @classmethod
    def tool_must_be_dotted(cls, v: str) -> str:
        if not v or "." not in v or any(ch.isspace() for ch in v):
            raise ValueError("tool must be a canonical dotted Tool ID")
        return v


class SkillRiskSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    effective: RiskLevel = RiskLevel.L0
    per_step: list[RiskLevel] = Field(default_factory=list)


class SkillProvenance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    created_by: Literal["user_explicit"] = "user_explicit"
    created_via: Literal["voice", "text", "api"] = "text"
    created_from: str = "direct_instruction"
    source_session: str | None = None
    confirmed: bool = False
    confirmation_id: str | None = None
    authority: LearningAuthority = LearningAuthority.LOCAL_USER_EXPLICIT


# Keys that must never appear in skill args or metadata.
FORBIDDEN_SKILL_KEYS = frozenset(
    {
        "command",
        "python",
        "shell",
        "powershell",
        "bash",
        "cmd",
        "executable_path",
        "skip_confirmation",
        "override_policy",
        "admin",
        "allow_shell",
        "script",
        "code",
        "eval",
        "exec",
    }
)


class LearnedSkill(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skill_id: str
    name: str
    description: str = ""
    trigger_phrases: list[str] = Field(default_factory=list)
    intent_examples: list[str] = Field(default_factory=list)
    steps: list[SkillStep] = Field(default_factory=list)
    parameters: list[SkillParameter] = Field(default_factory=list)
    created_from: str = "direct_instruction"
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    version: int = 1
    enabled: bool = True
    status: SkillStatus = SkillStatus.ENABLED
    risk_summary: SkillRiskSummary = Field(default_factory=SkillRiskSummary)
    required_capabilities: list[str] = Field(default_factory=list)
    confirmation_policy: Literal["respect_step_policy"] = "respect_step_policy"
    failure_policy: Literal["stop_on_failure", "continue_safe"] = "stop_on_failure"
    owner: Literal["local_user"] = "local_user"
    provenance: SkillProvenance = Field(default_factory=SkillProvenance)
    invalid_reason: str | None = None

    def to_yaml_dict(self) -> dict[str, Any]:
        data = self.model_dump(mode="json")
        return data


class LearnedAlias(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alias_id: str
    phrase: str
    target_kind: Literal["application_id", "tool_args", "vocabulary"] = "application_id"
    target_value: str
    application_id: str | None = None
    confidence: float = 1.0
    source: str = "user_explicit"
    enabled: bool = True
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class ApplicationCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str
    publisher: str | None = None
    resolved_identity: str
    launch_type: Literal["path", "app_uri", "shell_app"] = "shell_app"
    source: str
    confidence: float = Field(ge=0.0, le=1.0)


class ApplicationEnrollmentProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proposal_id: str
    requested_name: str
    candidate: ApplicationCandidate | None = None
    status: Literal["pending", "confirmed", "rejected", "not_found"] = "pending"
    created_at: datetime = Field(default_factory=utc_now)


class BehaviorCorrectionProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proposal_id: str
    trigger_phrase: str
    old_interpretation: dict[str, Any] = Field(default_factory=dict)
    proposed_interpretation: dict[str, Any] = Field(default_factory=dict)
    status: Literal["pending", "confirmed", "rejected"] = "pending"
    created_at: datetime = Field(default_factory=utc_now)


class SkillModificationProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proposal_id: str
    skill_id: str
    current_version: int
    proposed_skill: LearnedSkill
    diff_summary: str
    status: Literal["pending", "confirmed", "rejected"] = "pending"
    created_at: datetime = Field(default_factory=utc_now)


class PersonaPreferenceProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proposal_id: str
    key: str
    value: Any
    speak_preview: str
    status: Literal["pending", "confirmed", "rejected"] = "pending"
    created_at: datetime = Field(default_factory=utc_now)


class ImprovementSuggestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    suggestion_id: str
    kind: Literal["skill_from_repetition", "missing_capability", "developer_bridge"]
    summary: str
    proposed_skill_name: str | None = None
    proposed_steps: list[SkillStep] = Field(default_factory=list)
    status: Literal["pending", "accepted", "rejected"] = "pending"
    created_at: datetime = Field(default_factory=utc_now)


class SkillStepOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    index: int
    tool: str
    args: dict[str, Any] = Field(default_factory=dict)
    status: Literal["OPENED", "COMPLETED", "FAILED", "POLICY_DENIED", "CONFIRMATION_REQUIRED", "SKIPPED"]
    error_code: str | None = None
    result_payload: dict[str, Any] = Field(default_factory=dict)


class SkillExecutionReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid")

    receipt_id: str
    skill_id: str
    version: int
    session_id: str | None = None
    steps_requested: int
    steps_completed: int
    steps_failed: int
    outcomes: list[SkillStepOutcome] = Field(default_factory=list)
    policy_decisions: list[dict[str, Any]] = Field(default_factory=list)
    confirmations: list[str] = Field(default_factory=list)
    duration_ms: float = 0.0
    result: Literal["success", "partial", "failed", "paused_confirmation"] = "success"
    occurred_at: datetime = Field(default_factory=utc_now)


class SkillDryRunResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skill_id: str
    name: str
    version: int
    steps: list[dict[str, Any]] = Field(default_factory=list)
    risk_summary: SkillRiskSummary = Field(default_factory=SkillRiskSummary)
    speak_text: str = ""


class SkillMatchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: SkillMatchKind
    skill: LearnedSkill | None = None
    alias: LearnedAlias | None = None
    candidates: list[LearnedSkill] = Field(default_factory=list)
    confidence: float = 0.0
    reason_code: str = "no_match"


class TeachSession(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str
    state: TeachSessionState = TeachSessionState.CREATED
    name: str | None = None
    recorded_steps: list[SkillStep] = Field(default_factory=list)
    trigger_phrases: list[str] = Field(default_factory=list)
    created_via: Literal["voice", "text", "api"] = "text"
    conversation_session_id: str | None = None
    preview_text: str | None = None
    error: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class VocabularyCorrection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    correction_id: str
    recognized: str
    canonical: str
    applied_count: int = 0
    enabled: bool = True
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class AssistantAdaptationStats(BaseModel):
    model_config = ConfigDict(extra="forbid")

    learned_aliases: int = 0
    learned_skills: int = 0
    user_corrections: int = 0
    skill_executions: int = 0
    success_count: int = 0
    failure_count: int = 0
    ambiguous_matches: int = 0
    suggestions_accepted: int = 0
    suggestions_rejected: int = 0


class LearningLimits(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_steps_per_skill: int = 12
    max_skills: int = 50
    max_trigger_phrases: int = 8
    max_skill_name_length: int = 64
    max_teach_session_duration_s: int = 600
    adaptive_suggestions_enabled: bool = False
