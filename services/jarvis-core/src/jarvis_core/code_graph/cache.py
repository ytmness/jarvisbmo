from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class GraphCacheEntry:
    project_id: str
    graph_hash: str
    payload: Any


class GraphMemoryCache:
    def __init__(self) -> None:
        self._entries: dict[str, GraphCacheEntry] = {}

    def get(self, project_id: str, graph_hash: str) -> Any | None:
        entry = self._entries.get(project_id)
        if entry and entry.graph_hash == graph_hash:
            return entry.payload
        return None

    def put(self, project_id: str, graph_hash: str, payload: Any) -> None:
        self._entries[project_id] = GraphCacheEntry(project_id, graph_hash, payload)

    def invalidate(self, project_id: str) -> None:
        self._entries.pop(project_id, None)
