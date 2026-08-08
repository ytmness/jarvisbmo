"""Graph delta between baseline and worktree candidate graphs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Iterable

from jarvis_developer_contracts.models import GraphDelta


class GraphDeltaService:
    def __init__(
        self,
        *,
        backend: Any | None = None,
        reader: Any | None = None,
        repo_root: Path | None = None,
        build_runner: Callable[..., Any] | None = None,
    ) -> None:
        self.backend = backend
        self.reader = reader
        self.repo_root = Path(repo_root) if repo_root else None
        self.build_runner = build_runner

    def output_dir(self, session_id: str) -> Path:
        base = self.repo_root or Path(".")
        path = base / "data" / "runtime" / "developer" / session_id / "graphs"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def build_worktree_graph(
        self,
        session_id: str,
        worktree: Path,
        *,
        project_id: str = "",
    ) -> Path:
        out_dir = self.output_dir(session_id)
        graph_path = out_dir / "graph.json"
        if self.build_runner is not None:
            result = self.build_runner(
                session_id=session_id,
                worktree=worktree,
                output_dir=out_dir,
                project_id=project_id,
            )
            if isinstance(result, Path):
                return result
            return graph_path
        # Stub: empty graph when no runner is injected.
        payload = {"nodes": [], "edges": [], "meta": {"stub": True, "project_id": project_id}}
        graph_path.write_text(json.dumps(payload), encoding="utf-8")
        return graph_path

    @staticmethod
    def _ids(items: Iterable[Any]) -> set[str]:
        out: set[str] = set()
        for item in items:
            if isinstance(item, str):
                out.add(item)
            elif isinstance(item, dict) and item.get("id") is not None:
                out.add(str(item["id"]))
            else:
                out.add(str(item))
        return out

    def compare(
        self,
        before_nodes: Iterable[Any],
        before_edges: Iterable[Any],
        after_nodes: Iterable[Any],
        after_edges: Iterable[Any],
    ) -> GraphDelta:
        bn = self._ids(before_nodes)
        an = self._ids(after_nodes)
        be = self._ids(before_edges)
        ae = self._ids(after_edges)
        added_nodes = sorted(an - bn)
        removed_nodes = sorted(bn - an)
        added_edges = sorted(ae - be)
        removed_edges = sorted(be - ae)
        affected = sorted({*added_nodes, *removed_nodes})
        summary = (
            f"+{len(added_nodes)}/-{len(removed_nodes)} nodes, "
            f"+{len(added_edges)}/-{len(removed_edges)} edges"
        )
        return GraphDelta(
            added_nodes=added_nodes,
            removed_nodes=removed_nodes,
            added_edges=added_edges,
            removed_edges=removed_edges,
            changed_relationships=[],
            affected_regions=affected[:32],
            summary=summary,
        )

    def compare_files(self, before_path: Path, after_path: Path) -> GraphDelta:
        def _load(path: Path) -> tuple[list[Any], list[Any]]:
            if not path.is_file():
                return [], []
            if self.reader is not None and hasattr(self.reader, "load_obj"):
                obj = self.reader.load_obj(path)
                nodes = getattr(obj, "nodes", None) or (obj.get("nodes") if isinstance(obj, dict) else [])
                edges = getattr(obj, "edges", None) or (obj.get("edges") if isinstance(obj, dict) else [])
                return list(nodes or []), list(edges or [])
            data = json.loads(path.read_text(encoding="utf-8"))
            return list(data.get("nodes") or []), list(data.get("edges") or [])

        bn, be = _load(before_path)
        an, ae = _load(after_path)
        return self.compare(bn, be, an, ae)
