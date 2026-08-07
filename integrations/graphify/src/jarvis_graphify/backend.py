from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any, Callable

from jarvis_graph_contracts.errors import GraphError, GraphErrorCode
from jarvis_graph_contracts.models import (
    GraphArtifactManifest,
    GraphFreshness,
    GraphOperation,
    GraphPath,
    GraphQuery,
    GraphQueryResult,
    ProjectGraphState,
    utc_now,
)

from jarvis_graphify.parser import GraphJsonReader
from jarvis_graphify.runner import GraphifyRunner
from jarvis_graphify.toolchain import resolve_runtime
from jarvis_graphify.validation import hash_file, validate_graph_file

ProjectInfo = dict[str, Any]
ResolveProject = Callable[[str], ProjectInfo]


class GraphifyBackend:
    """Graphify CLI for builds + GraphJsonReader for runtime queries."""

    def __init__(
        self,
        *,
        repo_root: Path,
        resolve_project: ResolveProject,
        reader: GraphJsonReader | None = None,
        extract_timeout_s: float = 600.0,
    ) -> None:
        self.repo_root = repo_root.resolve()
        self.resolve_project = resolve_project
        self.reader = reader or GraphJsonReader()
        self.extract_timeout_s = extract_timeout_s
        self._cache: dict[str, Any] = {}

    def _runtime(self):
        return resolve_runtime(self.repo_root)

    def _runner(self) -> GraphifyRunner:
        return GraphifyRunner(self._runtime(), timeout_s=self.extract_timeout_s)

    async def runtime_status(self) -> dict[str, Any]:
        try:
            runtime = self._runtime()
            runner = GraphifyRunner(runtime, timeout_s=30)
            version = await runner.verify_version()
            return {
                "expected_version": runtime.pin.version,
                "installed_version": version,
                "executable": str(runtime.executable),
                "verified": True,
                "source": "isolated-uv-tool",
                "sha256": runtime.sha256,
                "global_detected": True,
                "global_unused": True,
            }
        except GraphError as exc:
            return {
                "expected_version": None,
                "installed_version": None,
                "verified": False,
                "source": "missing",
                "error": exc.code.value,
                "message": exc.message,
            }

    def _active_graph(self, info: ProjectInfo) -> Path:
        return Path(info["graph_output_path"]) / "active" / "graph.json"

    def _load(self, info: ProjectInfo):
        path = self._active_graph(info)
        key = f"{info['project_id']}:{path}:{path.stat().st_mtime_ns if path.exists() else 0}"
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        graph = validate_graph_file(path, reader=self.reader)
        self._cache.clear()
        self._cache[key] = graph
        return graph

    async def project_status(self, project_id: str) -> ProjectGraphState:
        info = self.resolve_project(project_id)
        active = self._active_graph(info)
        if not active.exists():
            return ProjectGraphState(
                project_id=project_id,
                display_name=str(info.get("display_name") or project_id),
                freshness=GraphFreshness.MISSING,
            )
        manifest_path = active.parent / "manifest.json"
        manifest = None
        if manifest_path.exists():
            manifest = GraphArtifactManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
        stale = bool(info.get("is_stale"))
        return ProjectGraphState(
            project_id=project_id,
            display_name=str(info.get("display_name") or project_id),
            freshness=GraphFreshness.STALE if stale else GraphFreshness.FRESH,
            stale=stale,
            active_artifact_id=manifest.artifact_id if manifest else None,
            node_count=manifest.node_count if manifest else 0,
            edge_count=manifest.edge_count if manifest else 0,
            graphify_version=manifest.graphify_version if manifest else None,
            repo_commit=manifest.repo_commit if manifest else None,
            repo_branch=manifest.repo_branch if manifest else None,
        )

    async def build(self, project_id: str, *, force: bool = False) -> GraphArtifactManifest:
        info = self.resolve_project(project_id)
        out_root = Path(info["graph_output_path"])
        candidate = out_root / "candidate"
        active = out_root / "active"
        previous = out_root / "previous"
        if candidate.exists():
            shutil.rmtree(candidate)
        candidate.mkdir(parents=True, exist_ok=True)

        runner = self._runner()
        version = await runner.verify_version()
        started = time.perf_counter()
        result = await runner.run(
            [
                "extract",
                str(Path(info["repo_root"])),
                "--code-only",
                "--out",
                str(candidate),
            ],
            cwd=Path(info["repo_root"]),
        )
        if result.returncode != 0:
            raise GraphError(
                GraphErrorCode.GRAPH_BUILD_FAILED,
                f"extract failed rc={result.returncode}: {result.stderr[:500]}",
            )
        graph_path = candidate / "graphify-out" / "graph.json"
        if not graph_path.exists():
            # Some versions may write graph.json directly under --out
            alt = candidate / "graph.json"
            if alt.exists():
                graph_path = alt
            else:
                raise GraphError(GraphErrorCode.GRAPH_BUILD_FAILED, "graph.json not produced")

        graph = validate_graph_file(graph_path, reader=self.reader)
        graph_hash = hash_file(graph_path)
        manifest = GraphArtifactManifest(
            project_id=project_id,
            graphify_version=version,
            scan_mode="code-only",
            code_only=True,
            created_at=utc_now(),
            updated_at=utc_now(),
            repo_branch=info.get("repo_branch"),
            repo_commit=info.get("repo_commit"),
            repo_dirty=bool(info.get("repo_dirty")),
            node_count=len(graph.nodes),
            edge_count=len(graph.edges),
            source_file_count=int(info.get("source_file_count") or 0),
            graph_hash=graph_hash,
            output_path=str(active),
            extraction_result="ok",
            validation_result="ok",
            source_fingerprint=str(info.get("source_fingerprint") or ""),
            metadata={"build_ms": int((time.perf_counter() - started) * 1000), "force": force},
        )

        # Stage validated files at candidate root for atomic promote.
        staged_graph = candidate / "graph.json"
        if graph_path.resolve() != staged_graph.resolve():
            shutil.copy2(graph_path, staged_graph)
        (candidate / "manifest.json").write_text(
            manifest.model_dump_json(indent=2),
            encoding="utf-8",
        )

        if previous.exists():
            shutil.rmtree(previous)
        if active.exists():
            active.rename(previous)
        candidate.rename(active)
        self._cache.clear()
        return manifest.model_copy(update={"output_path": str(active)})

    def _gate_stale(self, request: GraphQuery, info: ProjectInfo) -> GraphQueryResult | None:
        if info.get("is_stale") and not request.allow_stale:
            return GraphQueryResult(
                project_id=request.project_id,
                freshness=GraphFreshness.STALE,
                stale=True,
                operation=request.operation,
                error_code=GraphErrorCode.GRAPH_STALE.value,
                message="graph is stale",
            )
        return None

    async def query(self, request: GraphQuery) -> GraphQueryResult:
        info = self.resolve_project(request.project_id)
        blocked = self._gate_stale(request, info)
        if blocked:
            return blocked
        t0 = time.perf_counter()
        graph = self._load(info)
        nodes = self.reader.search(graph, request.query, limit=request.max_nodes)
        node_ids = {n.node_id for n in nodes}
        edges = [
            e
            for e in graph.edges
            if (e.source_id in node_ids or e.target_id in node_ids)
            and (request.include_ambiguous or e.confidence.value != "AMBIGUOUS")
            and (request.include_inferred or e.confidence.value != "INFERRED")
        ][: request.max_edges]
        manifest = self._manifest(info)
        return GraphQueryResult(
            project_id=request.project_id,
            artifact_id=manifest.artifact_id if manifest else None,
            freshness=GraphFreshness.STALE if info.get("is_stale") else GraphFreshness.FRESH,
            stale=bool(info.get("is_stale")),
            operation=GraphOperation.QUERY,
            matched_nodes=nodes,
            matched_edges=edges,
            truncation=len(nodes) >= request.max_nodes,
            duration_ms=int((time.perf_counter() - t0) * 1000),
            query_type="search",
        )

    async def path(self, request: GraphQuery) -> GraphPath:
        info = self.resolve_project(request.project_id)
        if info.get("is_stale") and not request.allow_stale:
            return GraphPath(
                project_id=request.project_id,
                freshness=GraphFreshness.STALE,
                stale=True,
                found=False,
            )
        graph = self._load(info)
        src = self.reader.resolve_node(graph, request.query)
        dst = self.reader.resolve_node(graph, request.target or "")
        if not src or not dst:
            return GraphPath(
                project_id=request.project_id,
                freshness=GraphFreshness.FRESH,
                found=False,
                undirected=request.undirected,
            )
        nodes, edges = self.reader.shortest_path(
            graph,
            src.node_id,
            dst.node_id,
            undirected=request.undirected,
        )
        return GraphPath(
            project_id=request.project_id,
            nodes=nodes,
            edges=edges,
            hop_count=max(0, len(nodes) - 1),
            freshness=GraphFreshness.STALE if info.get("is_stale") else GraphFreshness.FRESH,
            stale=bool(info.get("is_stale")),
            found=bool(nodes),
            undirected=request.undirected,
        )

    async def explain(self, request: GraphQuery) -> GraphQueryResult:
        return await self._node_view(request, GraphOperation.EXPLAIN, mode="neighbors")

    async def neighbors(self, request: GraphQuery) -> GraphQueryResult:
        return await self._node_view(request, GraphOperation.NEIGHBORS, mode="neighbors")

    async def dependents(self, request: GraphQuery) -> GraphQueryResult:
        return await self._node_view(request, GraphOperation.DEPENDENTS, mode="dependents")

    async def get_node(self, project_id: str, node_id: str) -> GraphQueryResult:
        return await self.explain(
            GraphQuery(project_id=project_id, operation=GraphOperation.EXPLAIN, query=node_id)
        )

    async def _node_view(self, request: GraphQuery, op: GraphOperation, *, mode: str) -> GraphQueryResult:
        info = self.resolve_project(request.project_id)
        blocked = self._gate_stale(request, info)
        if blocked:
            return blocked.model_copy(update={"operation": op})
        graph = self._load(info)
        node = self.reader.resolve_node(graph, request.query)
        if not node:
            return GraphQueryResult(
                project_id=request.project_id,
                freshness=GraphFreshness.FRESH,
                operation=op,
                error_code=GraphErrorCode.NODE_NOT_FOUND.value,
            )
        if mode == "dependents":
            nodes, edges = self.reader.dependents(
                graph,
                node.node_id,
                limit=request.max_edges,
                include_inferred=request.include_inferred,
                include_ambiguous=request.include_ambiguous,
            )
        else:
            nodes, edges = self.reader.neighbors(
                graph,
                node.node_id,
                limit=request.max_edges,
                include_inferred=request.include_inferred,
                include_ambiguous=request.include_ambiguous,
            )
        manifest = self._manifest(info)
        return GraphQueryResult(
            project_id=request.project_id,
            artifact_id=manifest.artifact_id if manifest else None,
            freshness=GraphFreshness.STALE if info.get("is_stale") else GraphFreshness.FRESH,
            stale=bool(info.get("is_stale")),
            operation=op,
            matched_nodes=nodes[: request.max_nodes],
            matched_edges=edges[: request.max_edges],
        )

    def _manifest(self, info: ProjectInfo) -> GraphArtifactManifest | None:
        path = Path(info["graph_output_path"]) / "active" / "manifest.json"
        if not path.exists():
            return None
        return GraphArtifactManifest.model_validate_json(path.read_text(encoding="utf-8"))
