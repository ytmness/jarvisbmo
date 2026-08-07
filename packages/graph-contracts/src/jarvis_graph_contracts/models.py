from __future__ import annotations

from datetime import datetime, timedelta, timezone
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from jarvis_contracts.ids import new_id


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class GraphConfidence(StrEnum):
    EXTRACTED = "EXTRACTED"
    INFERRED = "INFERRED"
    AMBIGUOUS = "AMBIGUOUS"


class GraphFreshness(StrEnum):
    MISSING = "missing"
    FRESH = "fresh"
    STALE = "stale"
    BUILDING = "building"
    INVALID = "invalid"
    FAILED = "failed"


class GraphUpdatePolicy(StrEnum):
    MANUAL = "manual"
    ON_QUERY = "on_query"


class GraphOperation(StrEnum):
    QUERY = "query"
    PATH = "path"
    EXPLAIN = "explain"
    NEIGHBORS = "neighbors"
    DEPENDENTS = "dependents"
    STATUS = "status"


class GraphSourceLocation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = ""
    start_line: int | None = None
    end_line: int | None = None
    raw: str | None = None


class GraphNodeRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    node_id: str
    label: str = ""
    node_type: str = "code"
    source_path: str = ""
    source_location: GraphSourceLocation | None = None
    community: str | int | None = None
    confidence: GraphConfidence | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class GraphEdgeRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    edge_id: str | None = None
    source_id: str
    target_id: str
    relation: str
    confidence: GraphConfidence = GraphConfidence.EXTRACTED
    confidence_score: float | None = None
    source_location: GraphSourceLocation | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class GraphQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str = Field(min_length=1, max_length=64)
    operation: GraphOperation = GraphOperation.QUERY
    query: str = Field(default="", max_length=500)
    target: str | None = Field(default=None, max_length=500)
    max_nodes: int = Field(default=24, ge=1, le=100)
    max_edges: int = Field(default=40, ge=1, le=200)
    budget_chars: int = Field(default=6000, ge=256, le=20000)
    allowed_relations: list[str] = Field(default_factory=list)
    include_inferred: bool = True
    include_ambiguous: bool = False
    allow_stale: bool = False
    undirected: bool = True
    require_commit: str | None = None
    request_id: str | None = None
    session_id: str | None = None


class GraphQueryResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    artifact_id: str | None = None
    freshness: GraphFreshness
    stale: bool = False
    operation: GraphOperation
    matched_nodes: list[GraphNodeRef] = Field(default_factory=list)
    matched_edges: list[GraphEdgeRef] = Field(default_factory=list)
    truncation: bool = False
    duration_ms: int = 0
    query_type: str = "search"
    provenance: dict[str, Any] = Field(default_factory=dict)
    error_code: str | None = None
    message: str = ""


class GraphPath(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    nodes: list[GraphNodeRef] = Field(default_factory=list)
    edges: list[GraphEdgeRef] = Field(default_factory=list)
    hop_count: int = 0
    freshness: GraphFreshness = GraphFreshness.MISSING
    stale: bool = False
    ambiguous: bool = False
    undirected: bool = True
    found: bool = False


class GraphSourceRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    node_id: str
    path: str
    start_line: int | None = None
    end_line: int | None = None
    reason_selected: str = ""


class GraphContextPack(BaseModel):
    model_config = ConfigDict(extra="forbid")

    context_pack_id: str = Field(default_factory=lambda: new_id("gcp"))
    project_id: str
    artifact_id: str | None = None
    freshness: GraphFreshness
    stale: bool = False
    nodes: list[GraphNodeRef] = Field(default_factory=list)
    relationships: list[GraphEdgeRef] = Field(default_factory=list)
    source_references: list[GraphSourceRef] = Field(default_factory=list)
    reason_selected: str = ""
    max_chars: int = 6000
    actual_chars: int = 0
    truncation: bool = False
    confidence_summary: dict[str, int] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)
    expires_at: datetime = Field(default_factory=lambda: utc_now() + timedelta(minutes=15))


class GraphArtifactManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    artifact_id: str = Field(default_factory=lambda: new_id("gart"))
    project_id: str
    graphify_version: str = ""
    scan_mode: str = "deep"
    code_only: bool = True
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    repo_branch: str | None = None
    repo_commit: str | None = None
    repo_dirty: bool = False
    node_count: int = 0
    edge_count: int = 0
    source_file_count: int = 0
    graph_hash: str = ""
    graph_schema_version: str | None = None
    output_path: str = ""
    extraction_result: Literal["ok", "failed", "partial"] = "ok"
    validation_result: Literal["ok", "failed"] = "ok"
    source_fingerprint: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class ProjectGraphState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    display_name: str = ""
    enabled: bool = True
    graph_enabled: bool = True
    freshness: GraphFreshness = GraphFreshness.MISSING
    update_policy: GraphUpdatePolicy = GraphUpdatePolicy.MANUAL
    active_artifact_id: str | None = None
    node_count: int = 0
    edge_count: int = 0
    graphify_version: str | None = None
    repo_commit: str | None = None
    repo_branch: str | None = None
    stale: bool = False
    message: str = ""


class SourceContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    path: str
    start_line: int
    end_line: int
    text: str
    redacted: bool = False
    chars: int = 0
