from __future__ import annotations

from typing import Any

from jarvis_graph_contracts.models import (
    GraphArtifactManifest,
    GraphConfidence,
    GraphEdgeRef,
    GraphFreshness,
    GraphNodeRef,
    GraphOperation,
    GraphPath,
    GraphQuery,
    GraphQueryResult,
    GraphSourceLocation,
    ProjectGraphState,
)


class FakeCodeGraphBackend:
    """In-memory backend for offline default tests."""

    def __init__(self) -> None:
        self.projects = {
            "jarvis": ProjectGraphState(
                project_id="jarvis",
                display_name="Jarvis",
                freshness=GraphFreshness.FRESH,
                active_artifact_id="gart_fake",
                node_count=4,
                edge_count=3,
                graphify_version="fake",
                repo_commit="abc1234",
                repo_branch="main",
            )
        }
        self.nodes = {
            "n_broker": GraphNodeRef(
                node_id="n_broker",
                label="ToolBroker",
                source_path="packages/tool-sdk/src/jarvis_tool_sdk/broker.py",
                source_location=GraphSourceLocation(path="packages/tool-sdk/src/jarvis_tool_sdk/broker.py", start_line=20, end_line=40),
            ),
            "n_policy": GraphNodeRef(
                node_id="n_policy",
                label="PolicyEngine",
                source_path="packages/policy-engine/src/jarvis_policy/engine.py",
                source_location=GraphSourceLocation(path="packages/policy-engine/src/jarvis_policy/engine.py", start_line=35, end_line=60),
            ),
            "n_orch": GraphNodeRef(
                node_id="n_orch",
                label="AiOrchestrator",
                source_path="services/jarvis-core/src/jarvis_core/ai/orchestrator.py",
                source_location=GraphSourceLocation(path="services/jarvis-core/src/jarvis_core/ai/orchestrator.py", start_line=1, end_line=40),
            ),
            "n_mem": GraphNodeRef(
                node_id="n_mem",
                label="MemoryService",
                source_path="services/jarvis-core/src/jarvis_core/memory/service.py",
                source_location=GraphSourceLocation(path="services/jarvis-core/src/jarvis_core/memory/service.py", start_line=1, end_line=40),
            ),
        }
        self.edges = [
            GraphEdgeRef(source_id="n_broker", target_id="n_policy", relation="uses", confidence=GraphConfidence.EXTRACTED),
            GraphEdgeRef(source_id="n_orch", target_id="n_broker", relation="uses", confidence=GraphConfidence.INFERRED),
            GraphEdgeRef(source_id="n_mem", target_id="n_policy", relation="uses", confidence=GraphConfidence.AMBIGUOUS),
        ]
        self._stale = False
        self.build_count = 0

    async def runtime_status(self) -> dict[str, Any]:
        return {
            "expected_version": "fake",
            "installed_version": "fake",
            "verified": True,
            "source": "fake",
            "global_detected": False,
        }

    async def project_status(self, project_id: str) -> ProjectGraphState:
        state = self.projects.get(project_id)
        if state is None:
            return ProjectGraphState(project_id=project_id, freshness=GraphFreshness.MISSING, message="not registered")
        if self._stale:
            return state.model_copy(update={"freshness": GraphFreshness.STALE, "stale": True})
        return state

    async def build(self, project_id: str, *, force: bool = False) -> GraphArtifactManifest:
        self.build_count += 1
        self._stale = False
        state = self.projects[project_id]
        state.freshness = GraphFreshness.FRESH
        state.stale = False
        return GraphArtifactManifest(
            artifact_id="gart_fake",
            project_id=project_id,
            graphify_version="fake",
            node_count=len(self.nodes),
            edge_count=len(self.edges),
            graph_hash="fakehash",
            validation_result="ok",
            extraction_result="ok",
        )

    def mark_stale(self) -> None:
        self._stale = True

    def _ensure(self, request: GraphQuery) -> GraphQueryResult | None:
        if request.project_id not in self.projects:
            return GraphQueryResult(
                project_id=request.project_id,
                freshness=GraphFreshness.MISSING,
                operation=request.operation,
                error_code="PROJECT_NOT_REGISTERED",
                message="project not registered",
            )
        if self._stale and not request.allow_stale:
            return GraphQueryResult(
                project_id=request.project_id,
                freshness=GraphFreshness.STALE,
                stale=True,
                operation=request.operation,
                error_code="GRAPH_STALE",
                message="graph is stale",
            )
        return None

    def _filter_edges(self, request: GraphQuery) -> list[GraphEdgeRef]:
        out = []
        for e in self.edges:
            if e.confidence == GraphConfidence.AMBIGUOUS and not request.include_ambiguous:
                continue
            if e.confidence == GraphConfidence.INFERRED and not request.include_inferred:
                continue
            out.append(e)
        return out

    async def query(self, request: GraphQuery) -> GraphQueryResult:
        blocked = self._ensure(request)
        if blocked:
            return blocked
        q = request.query.lower()
        tokens = [t for t in q.replace("/", " ").split() if t]
        nodes = []
        for n in self.nodes.values():
            hay = f"{n.label} {n.node_id}".lower()
            if q in hay or any(t in hay for t in tokens):
                nodes.append(n)
        edges = [e for e in self._filter_edges(request) if e.source_id in {n.node_id for n in nodes} or e.target_id in {n.node_id for n in nodes}]
        return GraphQueryResult(
            project_id=request.project_id,
            artifact_id="gart_fake",
            freshness=GraphFreshness.STALE if self._stale else GraphFreshness.FRESH,
            stale=self._stale,
            operation=GraphOperation.QUERY,
            matched_nodes=nodes[: request.max_nodes],
            matched_edges=edges[: request.max_edges],
        )

    async def path(self, request: GraphQuery) -> GraphPath:
        blocked = self._ensure(request)
        if blocked:
            return GraphPath(project_id=request.project_id, freshness=blocked.freshness, stale=blocked.stale, found=False)
        src = next((n for n in self.nodes.values() if n.label == request.query or n.node_id == request.query), None)
        dst = next((n for n in self.nodes.values() if n.label == request.target or n.node_id == request.target), None)
        if not src or not dst:
            return GraphPath(project_id=request.project_id, freshness=GraphFreshness.FRESH, found=False)
        # Fake BFS on filtered edges
        edges = self._filter_edges(request)
        # special-case known path
        if src.label == "AiOrchestrator" and dst.label == "ToolBroker":
            return GraphPath(
                project_id=request.project_id,
                nodes=[src, self.nodes["n_broker"]],
                edges=[e for e in edges if e.source_id == "n_orch" and e.target_id == "n_broker"],
                hop_count=1,
                freshness=GraphFreshness.STALE if self._stale else GraphFreshness.FRESH,
                stale=self._stale,
                found=True,
                undirected=request.undirected,
            )
        if src.label == "ToolBroker" and dst.label == "PolicyEngine":
            return GraphPath(
                project_id=request.project_id,
                nodes=[src, dst],
                edges=[e for e in edges if e.source_id == "n_broker" and e.target_id == "n_policy"],
                hop_count=1,
                freshness=GraphFreshness.FRESH,
                found=True,
            )
        return GraphPath(project_id=request.project_id, freshness=GraphFreshness.FRESH, found=False)

    async def explain(self, request: GraphQuery) -> GraphQueryResult:
        node = next((n for n in self.nodes.values() if n.label == request.query or n.node_id == request.query), None)
        if node is None:
            return GraphQueryResult(
                project_id=request.project_id,
                freshness=GraphFreshness.FRESH,
                operation=GraphOperation.EXPLAIN,
                error_code="NODE_NOT_FOUND",
            )
        edges = [e for e in self._filter_edges(request) if e.source_id == node.node_id or e.target_id == node.node_id]
        ids = {node.node_id, *[e.source_id for e in edges], *[e.target_id for e in edges]}
        return GraphQueryResult(
            project_id=request.project_id,
            artifact_id="gart_fake",
            freshness=GraphFreshness.STALE if self._stale else GraphFreshness.FRESH,
            stale=self._stale,
            operation=GraphOperation.EXPLAIN,
            matched_nodes=[self.nodes[i] for i in ids],
            matched_edges=edges,
        )

    async def neighbors(self, request: GraphQuery) -> GraphQueryResult:
        return await self.explain(request)

    async def dependents(self, request: GraphQuery) -> GraphQueryResult:
        node = next((n for n in self.nodes.values() if n.label == request.query or n.node_id == request.query), None)
        if node is None:
            return GraphQueryResult(
                project_id=request.project_id,
                freshness=GraphFreshness.FRESH,
                operation=GraphOperation.DEPENDENTS,
                error_code="NODE_NOT_FOUND",
            )
        edges = [e for e in self._filter_edges(request) if e.target_id == node.node_id]
        ids = {node.node_id, *[e.source_id for e in edges]}
        return GraphQueryResult(
            project_id=request.project_id,
            artifact_id="gart_fake",
            freshness=GraphFreshness.FRESH,
            operation=GraphOperation.DEPENDENTS,
            matched_nodes=[self.nodes[i] for i in ids],
            matched_edges=edges,
        )

    async def get_node(self, project_id: str, node_id: str) -> GraphQueryResult:
        node = self.nodes.get(node_id)
        if not node:
            return GraphQueryResult(
                project_id=project_id,
                freshness=GraphFreshness.FRESH,
                operation=GraphOperation.EXPLAIN,
                error_code="NODE_NOT_FOUND",
            )
        return GraphQueryResult(
            project_id=project_id,
            artifact_id="gart_fake",
            freshness=GraphFreshness.FRESH,
            operation=GraphOperation.EXPLAIN,
            matched_nodes=[node],
        )
