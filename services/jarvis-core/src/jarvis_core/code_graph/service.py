from __future__ import annotations

from typing import Any

from jarvis_contracts.models import EventEnvelope
from jarvis_contracts.ids import new_id
from jarvis_events.bus import InMemoryEventBus
from jarvis_graph_contracts.errors import GraphError, GraphErrorCode
from jarvis_graph_contracts.models import (
    GraphContextPack,
    GraphOperation,
    GraphPath,
    GraphQuery,
    GraphQueryResult,
    ProjectGraphState,
)
from jarvis_graph_contracts.ports import CodeGraphBackend

from jarvis_core.code_graph.context import GraphContextBuilder
from jarvis_core.code_graph.freshness import compute_freshness, load_active_manifest
from jarvis_core.code_graph.projects import (
    ProjectConfig,
    ProjectRegistry,
    git_identity,
    source_fingerprint,
)
from jarvis_core.code_graph.source import SourceSnippetService


class CodeGraphService:
    def __init__(
        self,
        *,
        registry: ProjectRegistry,
        backend: CodeGraphBackend,
        bus: InMemoryEventBus | None = None,
        source: SourceSnippetService | None = None,
    ) -> None:
        self.registry = registry
        self.backend = backend
        self.bus = bus
        self.source = source or SourceSnippetService()

    async def _emit(self, event_type: str, payload: dict[str, Any]) -> None:
        if self.bus is None:
            return
        await self.bus.publish(
            EventEnvelope(
                event_type=event_type,
                session_id=payload.get("session_id"),
                source="core",
                payload=payload,
            )
        )

    def list_projects(self) -> list[dict[str, Any]]:
        return [
            {
                "project_id": p.project_id,
                "display_name": p.display_name,
                "enabled": p.enabled,
                "graph_enabled": p.graph_enabled,
                "update_policy": p.update_policy.value,
                "allowed_profiles": list(p.allowed_profiles),
                "max_context_chars": p.max_context_chars,
            }
            for p in self.registry.list()
        ]

    def resolve_project_info(self, project_id: str) -> dict[str, Any]:
        project = self.registry.get(project_id)
        identity = git_identity(project.repo_root)
        fp = source_fingerprint(project.repo_root)
        manifest = load_active_manifest(project)
        freshness = compute_freshness(project, manifest)
        return {
            "project_id": project.project_id,
            "display_name": project.display_name,
            "repo_root": str(project.repo_root),
            "graph_output_path": str(project.graph_output_path),
            "allowed_profiles": list(project.allowed_profiles),
            "max_context_chars": project.max_context_chars,
            "update_policy": project.update_policy.value,
            "repo_commit": identity.get("repo_commit"),
            "repo_branch": identity.get("repo_branch"),
            "repo_dirty": identity.get("repo_dirty"),
            "source_fingerprint": fp,
            "is_stale": freshness.value == "stale",
            "freshness": freshness.value,
            "source_file_count": 0,
        }

    async def runtime_status(self) -> dict[str, Any]:
        return await self.backend.runtime_status()

    async def status(self, project_id: str | None = None) -> dict[str, Any]:
        if project_id:
            info = self.resolve_project_info(project_id)
            state = await self.backend.project_status(project_id)
            return {"project": info, "state": state.model_dump(mode="json")}
        return {
            "runtime": await self.runtime_status(),
            "projects": self.list_projects(),
        }

    async def build(self, project_id: str, *, force: bool = False) -> dict[str, Any]:
        info = self.resolve_project_info(project_id)
        await self._emit(
            "graph.artifact.build.started",
            {"project_id": project_id, "force": force},
        )
        try:
            # Refresh identity into resolver for backend manifest.
            self.resolve_project_info(project_id)
            manifest = await self.backend.build(project_id, force=force)
            # Persist fingerprint into promoted manifest if backend wrote one.
            await self._emit(
                "graph.artifact.build.completed",
                {
                    "project_id": project_id,
                    "artifact_id": manifest.artifact_id,
                    "node_count": manifest.node_count,
                    "edge_count": manifest.edge_count,
                    "graph_hash": manifest.graph_hash,
                },
            )
            await self._emit(
                "graph.artifact.activated",
                {"project_id": project_id, "artifact_id": manifest.artifact_id},
            )
            return manifest.model_dump(mode="json")
        except GraphError as exc:
            await self._emit(
                "graph.artifact.build.failed",
                {"project_id": project_id, "error": exc.code.value, "message": exc.message},
            )
            raise

    async def handle(self, request: GraphQuery) -> dict[str, Any]:
        # Enforce registry before backend.
        try:
            self.registry.get(request.project_id)
        except GraphError as exc:
            return {
                "ok": False,
                "error": exc.code.value,
                "message": exc.message,
            }
        await self._emit(
            "graph.query.started",
            {
                "project_id": request.project_id,
                "operation": request.operation.value,
                "session_id": request.session_id,
                "request_id": request.request_id,
            },
        )
        try:
            if request.operation == GraphOperation.STATUS:
                payload = await self.status(request.project_id)
                return {"ok": True, "result": payload}
            if request.operation == GraphOperation.PATH:
                path = await self.backend.path(request)
                await self._emit(
                    "graph.path.completed",
                    {
                        "project_id": request.project_id,
                        "found": path.found,
                        "hop_count": path.hop_count,
                        "stale": path.stale,
                    },
                )
                return {"ok": path.found or path.freshness.value != "stale", "path": path.model_dump(mode="json")}
            if request.operation == GraphOperation.EXPLAIN:
                result = await self.backend.explain(request)
            elif request.operation == GraphOperation.NEIGHBORS:
                result = await self.backend.neighbors(request)
            elif request.operation == GraphOperation.DEPENDENTS:
                result = await self.backend.dependents(request)
            else:
                result = await self.backend.query(request)
            if result.error_code:
                await self._emit(
                    "graph.query.failed",
                    {
                        "project_id": request.project_id,
                        "error": result.error_code,
                        "operation": request.operation.value,
                    },
                )
                return {"ok": False, "error": result.error_code, "result": result.model_dump(mode="json")}
            pack = GraphContextBuilder.build(
                result,
                max_nodes=request.max_nodes,
                max_edges=request.max_edges,
                max_chars=request.budget_chars,
                include_ambiguous=request.include_ambiguous,
            )
            await self._emit(
                "graph.context.created",
                {
                    "project_id": request.project_id,
                    "context_pack_id": pack.context_pack_id,
                    "node_count": len(pack.nodes),
                    "edge_count": len(pack.relationships),
                    "stale": pack.stale,
                },
            )
            await self._emit(
                "graph.query.completed",
                {
                    "project_id": request.project_id,
                    "operation": request.operation.value,
                    "node_count": len(result.matched_nodes),
                    "stale": result.stale,
                },
            )
            return {
                "ok": True,
                "result": result.model_dump(mode="json"),
                "context_pack": pack.model_dump(mode="json"),
            }
        except GraphError as exc:
            await self._emit(
                "graph.query.failed",
                {"project_id": request.project_id, "error": exc.code.value},
            )
            return {"ok": False, "error": exc.code.value, "message": exc.message}

    async def build_context_pack(self, request: GraphQuery) -> GraphContextPack:
        handled = await self.handle(request)
        if not handled.get("ok"):
            raise GraphError(
                handled.get("error") or GraphErrorCode.INTERNAL_ERROR,
                handled.get("message") or "graph query failed",
            )
        return GraphContextPack.model_validate(handled["context_pack"])

    async def release_sources(self, project_id: str, pack: GraphContextPack) -> list[dict[str, Any]]:
        project = self.registry.get(project_id)
        await self._emit(
            "graph.source.requested",
            {"project_id": project_id, "context_pack_id": pack.context_pack_id},
        )
        try:
            contexts = self.source.release(project, pack)
        except GraphError as exc:
            if exc.code == GraphErrorCode.SOURCE_REDACTED:
                await self._emit(
                    "graph.source.redacted",
                    {"project_id": project_id, "error": exc.code.value},
                )
            raise
        await self._emit(
            "graph.source.released",
            {
                "project_id": project_id,
                "file_count": len(contexts),
                "redacted": sum(1 for c in contexts if c.redacted),
            },
        )
        await self._emit(
            "graph.context.released",
            {"project_id": project_id, "context_pack_id": pack.context_pack_id},
        )
        return [c.model_dump(mode="json") for c in contexts]

    def project(self, project_id: str) -> ProjectConfig:
        return self.registry.get(project_id)
