from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from jarvis_graph_contracts.models import (
    GraphArtifactManifest,
    GraphPath,
    GraphQuery,
    GraphQueryResult,
    ProjectGraphState,
)


@runtime_checkable
class CodeGraphBackend(Protocol):
    """Port for structural code-graph backends. Core never imports Graphify CLI here."""

    async def runtime_status(self) -> dict[str, Any]: ...

    async def project_status(self, project_id: str) -> ProjectGraphState: ...

    async def build(self, project_id: str, *, force: bool = False) -> GraphArtifactManifest: ...

    async def query(self, request: GraphQuery) -> GraphQueryResult: ...

    async def path(self, request: GraphQuery) -> GraphPath: ...

    async def explain(self, request: GraphQuery) -> GraphQueryResult: ...

    async def neighbors(self, request: GraphQuery) -> GraphQueryResult: ...

    async def dependents(self, request: GraphQuery) -> GraphQueryResult: ...

    async def get_node(self, project_id: str, node_id: str) -> GraphQueryResult: ...
