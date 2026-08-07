from __future__ import annotations

from pathlib import Path

from jarvis_graph_contracts.models import GraphArtifactManifest, GraphFreshness
from jarvis_core.code_graph.projects import ProjectConfig, git_identity, source_fingerprint


def compute_freshness(project: ProjectConfig, manifest: GraphArtifactManifest | None) -> GraphFreshness:
    active = project.graph_output_path / "active" / "graph.json"
    if manifest is None or not active.exists():
        return GraphFreshness.MISSING
    if manifest.validation_result != "ok" or manifest.extraction_result == "failed":
        return GraphFreshness.INVALID
    identity = git_identity(project.repo_root)
    fp = source_fingerprint(project.repo_root)
    if manifest.source_fingerprint and manifest.source_fingerprint != fp:
        return GraphFreshness.STALE
    if manifest.repo_commit and identity.get("repo_commit") and manifest.repo_commit != identity["repo_commit"]:
        return GraphFreshness.STALE
    if identity.get("repo_dirty"):
        # Dirty tree may still match fingerprint; fingerprint is authoritative for source edits.
        pass
    return GraphFreshness.FRESH


def load_active_manifest(project: ProjectConfig) -> GraphArtifactManifest | None:
    path = project.graph_output_path / "active" / "manifest.json"
    if not path.is_file():
        return None
    return GraphArtifactManifest.model_validate_json(path.read_text(encoding="utf-8"))
