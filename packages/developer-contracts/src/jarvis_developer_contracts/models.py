from __future__ import annotations

from datetime import datetime, timedelta, timezone
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from jarvis_contracts.ids import new_id


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class DeveloperSessionStatus(StrEnum):
    CREATED = "CREATED"
    ANALYZING = "ANALYZING"
    PLANNED = "PLANNED"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    PREPARING_WORKTREE = "PREPARING_WORKTREE"
    IMPLEMENTING = "IMPLEMENTING"
    VALIDATING = "VALIDATING"
    TESTING = "TESTING"
    REVIEWING = "REVIEWING"
    READY_FOR_USER = "READY_FOR_USER"
    TESTS_FAILED = "TESTS_FAILED"
    REVIEW_BLOCKED = "REVIEW_BLOCKED"
    SCOPE_VIOLATION = "SCOPE_VIOLATION"
    SECRET_BLOCKED = "SECRET_BLOCKED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"
    CLOSED = "CLOSED"


VALID_TRANSITIONS: dict[DeveloperSessionStatus, frozenset[DeveloperSessionStatus]] = {
    DeveloperSessionStatus.CREATED: frozenset(
        {
            DeveloperSessionStatus.ANALYZING,
            DeveloperSessionStatus.CANCELLED,
            DeveloperSessionStatus.FAILED,
        }
    ),
    DeveloperSessionStatus.ANALYZING: frozenset(
        {
            DeveloperSessionStatus.PLANNED,
            DeveloperSessionStatus.WAITING_APPROVAL,
            DeveloperSessionStatus.CANCELLED,
            DeveloperSessionStatus.FAILED,
        }
    ),
    DeveloperSessionStatus.PLANNED: frozenset(
        {
            DeveloperSessionStatus.WAITING_APPROVAL,
            DeveloperSessionStatus.CANCELLED,
            DeveloperSessionStatus.FAILED,
        }
    ),
    DeveloperSessionStatus.WAITING_APPROVAL: frozenset(
        {
            DeveloperSessionStatus.PREPARING_WORKTREE,
            DeveloperSessionStatus.REJECTED,
            DeveloperSessionStatus.CANCELLED,
            DeveloperSessionStatus.FAILED,
        }
    ),
    DeveloperSessionStatus.PREPARING_WORKTREE: frozenset(
        {
            DeveloperSessionStatus.IMPLEMENTING,
            DeveloperSessionStatus.CANCELLED,
            DeveloperSessionStatus.FAILED,
        }
    ),
    DeveloperSessionStatus.IMPLEMENTING: frozenset(
        {
            DeveloperSessionStatus.VALIDATING,
            DeveloperSessionStatus.SCOPE_VIOLATION,
            DeveloperSessionStatus.SECRET_BLOCKED,
            DeveloperSessionStatus.CANCELLED,
            DeveloperSessionStatus.FAILED,
        }
    ),
    DeveloperSessionStatus.VALIDATING: frozenset(
        {
            DeveloperSessionStatus.TESTING,
            DeveloperSessionStatus.SECRET_BLOCKED,
            DeveloperSessionStatus.SCOPE_VIOLATION,
            DeveloperSessionStatus.IMPLEMENTING,  # fix iteration
            DeveloperSessionStatus.FAILED,
            DeveloperSessionStatus.CANCELLED,
        }
    ),
    DeveloperSessionStatus.TESTING: frozenset(
        {
            DeveloperSessionStatus.REVIEWING,
            DeveloperSessionStatus.TESTS_FAILED,
            DeveloperSessionStatus.IMPLEMENTING,  # fix iteration
            DeveloperSessionStatus.FAILED,
            DeveloperSessionStatus.CANCELLED,
        }
    ),
    DeveloperSessionStatus.REVIEWING: frozenset(
        {
            DeveloperSessionStatus.READY_FOR_USER,
            DeveloperSessionStatus.REVIEW_BLOCKED,
            DeveloperSessionStatus.FAILED,
            DeveloperSessionStatus.CANCELLED,
        }
    ),
    DeveloperSessionStatus.READY_FOR_USER: frozenset(
        {DeveloperSessionStatus.CLOSED, DeveloperSessionStatus.CANCELLED}
    ),
    DeveloperSessionStatus.TESTS_FAILED: frozenset(
        {DeveloperSessionStatus.CLOSED, DeveloperSessionStatus.CANCELLED}
    ),
    DeveloperSessionStatus.REVIEW_BLOCKED: frozenset(
        {DeveloperSessionStatus.CLOSED, DeveloperSessionStatus.CANCELLED}
    ),
    DeveloperSessionStatus.SCOPE_VIOLATION: frozenset(
        {DeveloperSessionStatus.CLOSED, DeveloperSessionStatus.CANCELLED}
    ),
    DeveloperSessionStatus.SECRET_BLOCKED: frozenset(
        {DeveloperSessionStatus.CLOSED, DeveloperSessionStatus.CANCELLED}
    ),
    DeveloperSessionStatus.REJECTED: frozenset({DeveloperSessionStatus.CLOSED}),
    DeveloperSessionStatus.CANCELLED: frozenset({DeveloperSessionStatus.CLOSED}),
    DeveloperSessionStatus.FAILED: frozenset({DeveloperSessionStatus.CLOSED}),
    DeveloperSessionStatus.CLOSED: frozenset(),
}


def can_transition(
    current: DeveloperSessionStatus, target: DeveloperSessionStatus
) -> bool:
    return target in VALID_TRANSITIONS.get(current, frozenset())


class NetworkPolicy(StrEnum):
    DENIED = "denied"
    ALLOWED = "allowed"


class DependencyPolicy(StrEnum):
    DECLARATIVE_ONLY = "declarative_only"
    DISABLED = "disabled"


class CommitPolicy(StrEnum):
    BLOCKED = "blocked"


class PatchResultStatus(StrEnum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    SCOPE_EXPANSION_REQUIRED = "scope_expansion_required"
    SOURCE_CHANGED = "source_changed"
    VALIDATION_FAILED = "validation_failed"


class ReviewSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    BLOCKING = "blocking"


class DeveloperProjectManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    default_branch: str = "main"
    development_enabled: bool = False
    worktree_enabled: bool = False
    write_enabled: bool = False
    allowed_source_extensions: list[str] = Field(
        default_factory=lambda: [".py", ".md", ".toml", ".yaml", ".yml", ".json", ".ts", ".tsx", ".js"]
    )
    forbidden_paths: list[str] = Field(
        default_factory=lambda: [
            ".git/**",
            ".cursor/**",
            ".env",
            ".env.*",
            "*.pem",
            "*.key",
            "credentials*",
            "data/runtime/**",
        ]
    )
    generated_paths: list[str] = Field(default_factory=list)
    test_commands: list[str] = Field(default_factory=list)
    lint_commands: list[str] = Field(default_factory=list)
    typecheck_commands: list[str] = Field(default_factory=list)
    build_commands: list[str] = Field(default_factory=list)
    graph_enabled: bool = True
    max_changed_files: int = 20
    max_diff_lines: int = 1500
    network_policy: NetworkPolicy = NetworkPolicy.DENIED
    dependency_policy: DependencyPolicy = DependencyPolicy.DECLARATIVE_ONLY
    commit_policy: CommitPolicy = CommitPolicy.BLOCKED
    max_fix_iterations: int = 3
    max_runs: int = 12
    max_reviewer_passes: int = 2
    max_source_requests_per_run: int = 8
    max_source_files: int = 12
    max_source_chars: int = 40000
    max_patch_proposals: int = 6
    session_ttl_hours: int = 24


class ChangePlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    change_plan_id: str = Field(default_factory=lambda: new_id("cpl"))
    objective: str
    interpretation: str = ""
    project_id: str
    base_commit: str
    graph_evidence: list[str] = Field(default_factory=list)
    source_evidence: list[str] = Field(default_factory=list)
    predicted_files: list[str] = Field(default_factory=list)
    predicted_new_files: list[str] = Field(default_factory=list)
    affected_components: list[str] = Field(default_factory=list)
    expected_behavior: str = ""
    tests_required: list[str] = Field(default_factory=list)
    commands_required: list[str] = Field(default_factory=list)
    dependency_changes: list[str] = Field(default_factory=list)
    schema_migration_changes: list[str] = Field(default_factory=list)
    risk_flags: list[str] = Field(default_factory=list)
    scope: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)
    rollback_concept: str = ""
    unknowns: list[str] = Field(default_factory=list)
    plan_hash: str = ""
    created_at: datetime = Field(default_factory=utc_now)


class DevelopmentScopeGrant(BaseModel):
    model_config = ConfigDict(extra="forbid")

    grant_id: str = Field(default_factory=lambda: new_id("dsg"))
    session_id: str
    change_plan_id: str
    project_id: str
    base_commit: str
    allowed_path_scopes: list[str] = Field(default_factory=list)
    forbidden_scopes: list[str] = Field(default_factory=list)
    max_files: int = 20
    max_diff_lines: int = 1500
    allowed_operations: list[str] = Field(
        default_factory=lambda: ["modify_file", "create_file"]
    )
    allowed_command_ids: list[str] = Field(default_factory=list)
    expires_at: datetime
    confirmation_id: str
    plan_hash: str
    created_at: datetime = Field(default_factory=utc_now)

    def is_expired(self, now: datetime | None = None) -> bool:
        now = now or utc_now()
        exp = self.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        return now >= exp


class ScopeExpansionProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proposal_id: str = Field(default_factory=lambda: new_id("sep"))
    session_id: str
    change_plan_id: str
    requested_paths: list[str]
    reason: str
    created_at: datetime = Field(default_factory=utc_now)


class ModifyFileOperation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    op: Literal["modify_file"] = "modify_file"
    relative_path: str
    expected_source_hash: str
    patch: str


class CreateFileOperation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    op: Literal["create_file"] = "create_file"
    relative_path: str
    content: str
    expected_absent: bool = True


class PatchProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proposal_id: str = Field(default_factory=lambda: new_id("pch"))
    developer_session_id: str
    change_plan_id: str
    base_commit: str
    operations: list[ModifyFileOperation | CreateFileOperation]
    reason: str = ""
    created_at: datetime = Field(default_factory=utc_now)


class WorkspaceFileMeta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    relative_path: str
    sha256: str | None = None
    size: int = 0
    is_symlink: bool = False


class WorkspaceSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_commit: str
    tracked: list[WorkspaceFileMeta] = Field(default_factory=list)
    untracked: list[str] = Field(default_factory=list)
    captured_at: datetime = Field(default_factory=utc_now)


class ChangeSet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    changed_files: list[str] = Field(default_factory=list)
    added: list[str] = Field(default_factory=list)
    modified: list[str] = Field(default_factory=list)
    deleted: list[str] = Field(default_factory=list)
    renamed: list[str] = Field(default_factory=list)
    lines_added: int = 0
    lines_removed: int = 0
    binary_changes: list[str] = Field(default_factory=list)
    diff_hash: str = ""
    scope_violations: list[str] = Field(default_factory=list)
    sensitive_files: list[str] = Field(default_factory=list)
    generated_files: list[str] = Field(default_factory=list)


class ValidationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step: str
    passed: bool
    exit_code: int | None = None
    summary: str = ""
    command_id: str | None = None
    duration_ms: int = 0
    details: dict[str, Any] = Field(default_factory=dict)


class GraphDelta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    added_nodes: list[str] = Field(default_factory=list)
    removed_nodes: list[str] = Field(default_factory=list)
    added_edges: list[str] = Field(default_factory=list)
    removed_edges: list[str] = Field(default_factory=list)
    changed_relationships: list[str] = Field(default_factory=list)
    affected_regions: list[str] = Field(default_factory=list)
    summary: str = ""


class CodeReviewFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    severity: ReviewSeverity
    title: str
    detail: str = ""
    path: str | None = None


class CodeReviewResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_id: str = Field(default_factory=lambda: new_id("rev"))
    findings: list[CodeReviewFinding] = Field(default_factory=list)
    blocking: bool = False
    summary: str = ""
    created_at: datetime = Field(default_factory=utc_now)


class CandidateChangeSet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: str = Field(default_factory=lambda: new_id("cds"))
    project_id: str
    developer_session_id: str
    base_commit: str
    worktree_branch: str
    worktree_identity: str = ""
    changed_files: list[str] = Field(default_factory=list)
    diff_hash: str = ""
    change_plan_id: str
    validation_summary: list[ValidationResult] = Field(default_factory=list)
    tests: list[ValidationResult] = Field(default_factory=list)
    graph_delta: GraphDelta | None = None
    review_result: CodeReviewResult | None = None
    blocking_findings: list[str] = Field(default_factory=list)
    workspace_status: str = ""
    ready_status: DeveloperSessionStatus = DeveloperSessionStatus.READY_FOR_USER
    created_at: datetime = Field(default_factory=utc_now)


class DeveloperUsage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    planner_runs: int = 0
    implementer_runs: int = 0
    reviewer_runs: int = 0
    fix_iterations: int = 0
    total_runs: int = 0
    tool_calls: int = 0
    duration_ms: int = 0
    input_tokens: int | None = None
    output_tokens: int | None = None


class DeveloperSession(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(default_factory=lambda: new_id("dev"))
    project_id: str
    user_request_id: str = ""
    user_request: str = ""
    base_branch: str = "main"
    base_commit: str = ""
    worktree_path: str = ""
    worktree_branch: str = ""
    agent_workspace_path: str = ""
    planner_run_id: str | None = None
    implementer_run_id: str | None = None
    reviewer_run_id: str | None = None
    change_plan_id: str | None = None
    change_plan: ChangePlan | None = None
    scope_grant: DevelopmentScopeGrant | None = None
    status: DeveloperSessionStatus = DeveloperSessionStatus.CREATED
    created_at: datetime = Field(default_factory=utc_now)
    expires_at: datetime = Field(
        default_factory=lambda: utc_now() + timedelta(hours=24)
    )
    planner_model: str | None = None
    implementer_model: str | None = None
    reviewer_model: str | None = None
    write_scope: list[str] = Field(default_factory=list)
    command_policy: list[str] = Field(default_factory=list)
    initial_graph_artifact_id: str | None = None
    final_graph_artifact_id: str | None = None
    candidate_change_set_id: str | None = None
    candidate: CandidateChangeSet | None = None
    usage: DeveloperUsage = Field(default_factory=DeveloperUsage)
    source_dirty: bool = False
    last_error: str | None = None
    applied_proposal_ids: list[str] = Field(default_factory=list)
    validation_results: list[ValidationResult] = Field(default_factory=list)
    graph_delta: GraphDelta | None = None
    review: CodeReviewResult | None = None
