from __future__ import annotations

import json
import re
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from jarvis_graph_contracts.errors import GraphError, GraphErrorCode
from jarvis_graph_contracts.models import (
    GraphConfidence,
    GraphEdgeRef,
    GraphNodeRef,
    GraphSourceLocation,
)


_MAX_GRAPH_BYTES = 80_000_000
_MAX_NODES = 50_000
_MAX_EDGES = 200_000


def _confidence(raw: Any) -> GraphConfidence:
    text = str(raw or "EXTRACTED").upper()
    if "AMBIG" in text:
        return GraphConfidence.AMBIGUOUS
    if "INFER" in text:
        return GraphConfidence.INFERRED
    return GraphConfidence.EXTRACTED


def _parse_location(raw: Any) -> GraphSourceLocation | None:
    if raw is None:
        return None
    if isinstance(raw, dict):
        return GraphSourceLocation(
            path=str(raw.get("path") or raw.get("file") or ""),
            start_line=_as_int(raw.get("start_line") or raw.get("line")),
            end_line=_as_int(raw.get("end_line") or raw.get("end")),
            raw=None,
        )
    text = str(raw)
    m = re.search(r"L?(\d+)(?:\s*[-–:]\s*L?(\d+))?", text)
    start = int(m.group(1)) if m else None
    end = int(m.group(2)) if m and m.group(2) else start
    return GraphSourceLocation(path="", start_line=start, end_line=end, raw=text)


def _as_int(value: Any) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


@dataclass
class LoadedGraph:
    nodes: dict[str, GraphNodeRef]
    edges: list[GraphEdgeRef]
    outbound: dict[str, list[GraphEdgeRef]] = field(default_factory=lambda: defaultdict(list))
    inbound: dict[str, list[GraphEdgeRef]] = field(default_factory=lambda: defaultdict(list))
    label_index: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))
    directed: bool = False
    raw_meta: dict[str, Any] = field(default_factory=dict)

    def by_label(self, label: str) -> list[GraphNodeRef]:
        ids = self.label_index.get(label.lower(), [])
        return [self.nodes[i] for i in ids if i in self.nodes]


class GraphJsonReader:
    """Defensive node-link graph.json reader (untrusted derived data)."""

    def __init__(
        self,
        *,
        max_bytes: int = _MAX_GRAPH_BYTES,
        max_nodes: int = _MAX_NODES,
        max_edges: int = _MAX_EDGES,
    ) -> None:
        self.max_bytes = max_bytes
        self.max_nodes = max_nodes
        self.max_edges = max_edges

    def load_path(self, path: Path) -> LoadedGraph:
        if not path.is_file():
            raise GraphError(GraphErrorCode.GRAPH_MISSING, f"missing {path}")
        size = path.stat().st_size
        if size > self.max_bytes:
            raise GraphError(GraphErrorCode.GRAPH_INVALID, "graph too large")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise GraphError(GraphErrorCode.GRAPH_INVALID, "malformed json") from exc
        if not isinstance(data, dict):
            raise GraphError(GraphErrorCode.GRAPH_INVALID, "root must be object")
        return self.load_obj(data)

    def load_obj(self, data: dict[str, Any]) -> LoadedGraph:
        nodes_raw = data.get("nodes")
        links_raw = data.get("links", data.get("edges"))
        if not isinstance(nodes_raw, list) or not isinstance(links_raw, list):
            raise GraphError(GraphErrorCode.GRAPH_INVALID, "nodes/links required")
        if len(nodes_raw) > self.max_nodes or len(links_raw) > self.max_edges:
            raise GraphError(GraphErrorCode.GRAPH_INVALID, "graph bomb limits exceeded")

        nodes: dict[str, GraphNodeRef] = {}
        label_index: dict[str, list[str]] = defaultdict(list)
        for item in nodes_raw:
            if not isinstance(item, dict):
                raise GraphError(GraphErrorCode.GRAPH_INVALID, "node must be object")
            node_id = str(item.get("id") or "").strip()
            if not node_id:
                raise GraphError(GraphErrorCode.GRAPH_INVALID, "node missing id")
            if node_id in nodes:
                raise GraphError(GraphErrorCode.GRAPH_INVALID, f"duplicate node id {node_id}")
            label = str(item.get("label") or item.get("name") or node_id)
            source_path = str(
                item.get("source_file")
                or item.get("file")
                or item.get("path")
                or (item.get("source") if isinstance(item.get("source"), str) else "")
                or ""
            )
            loc = _parse_location(item.get("source_location") or item.get("loc") or item.get("line"))
            if loc and not loc.path:
                loc = GraphSourceLocation(
                    path=source_path,
                    start_line=loc.start_line,
                    end_line=loc.end_line,
                    raw=loc.raw,
                )
            node = GraphNodeRef(
                node_id=node_id,
                label=label,
                node_type=str(item.get("type") or item.get("node_type") or "code"),
                source_path=source_path,
                source_location=loc,
                community=item.get("community_name") or item.get("community"),
                confidence=_confidence(item.get("confidence")) if item.get("confidence") else None,
            )
            nodes[node_id] = node
            label_index[label.lower()].append(node_id)

        edges: list[GraphEdgeRef] = []
        outbound: dict[str, list[GraphEdgeRef]] = defaultdict(list)
        inbound: dict[str, list[GraphEdgeRef]] = defaultdict(list)
        for idx, item in enumerate(links_raw):
            if not isinstance(item, dict):
                raise GraphError(GraphErrorCode.GRAPH_INVALID, "edge must be object")
            source_id = str(item.get("source") or item.get("src") or item.get("_src") or "")
            target_id = str(item.get("target") or item.get("tgt") or item.get("_tgt") or "")
            if source_id not in nodes or target_id not in nodes:
                raise GraphError(GraphErrorCode.GRAPH_INVALID, "broken edge ref")
            relation = str(item.get("relation") or item.get("type") or item.get("label") or "related")
            conf = _confidence(item.get("confidence") or item.get("confidence_level"))
            score = item.get("confidence_score") or item.get("score")
            try:
                score_f = float(score) if score is not None else None
            except (TypeError, ValueError):
                score_f = None
            edge = GraphEdgeRef(
                edge_id=str(item.get("id") or f"e{idx}"),
                source_id=source_id,
                target_id=target_id,
                relation=relation,
                confidence=conf,
                confidence_score=score_f,
                source_location=_parse_location(item.get("source_location") or item.get("loc")),
            )
            edges.append(edge)
            outbound[source_id].append(edge)
            inbound[target_id].append(edge)

        meta = {
            k: data.get(k)
            for k in ("built_at_commit", "directed", "multigraph", "graph")
            if k in data
        }
        return LoadedGraph(
            nodes=nodes,
            edges=edges,
            outbound=outbound,
            inbound=inbound,
            label_index=label_index,
            directed=bool(data.get("directed")),
            raw_meta=meta,
        )

    def search(self, graph: LoadedGraph, query: str, *, limit: int = 24) -> list[GraphNodeRef]:
        q = (query or "").strip().lower()
        if not q:
            return []
        tokens = [t for t in re.split(r"\W+", q) if t]
        scored: list[tuple[float, GraphNodeRef]] = []
        for node in graph.nodes.values():
            hay = f"{node.label} {node.node_id} {node.source_path}".lower()
            if q in hay:
                score = 10.0 + (5.0 if node.label.lower() == q else 0.0)
            else:
                hits = sum(1 for t in tokens if t in hay)
                if hits == 0:
                    continue
                score = float(hits)
            scored.append((score, node))
        scored.sort(key=lambda x: (-x[0], x[1].label))
        return [n for _, n in scored[:limit]]

    def resolve_node(self, graph: LoadedGraph, key: str) -> GraphNodeRef | None:
        if key in graph.nodes:
            return graph.nodes[key]
        matches = graph.by_label(key)
        if len(matches) == 1:
            return matches[0]
        if matches:
            return matches[0]
        found = self.search(graph, key, limit=1)
        return found[0] if found else None

    def neighbors(
        self,
        graph: LoadedGraph,
        node_id: str,
        *,
        limit: int = 40,
        include_inferred: bool = True,
        include_ambiguous: bool = False,
    ) -> tuple[list[GraphNodeRef], list[GraphEdgeRef]]:
        edges: list[GraphEdgeRef] = []
        for edge in list(graph.outbound.get(node_id, [])) + list(graph.inbound.get(node_id, [])):
            if edge.confidence == GraphConfidence.AMBIGUOUS and not include_ambiguous:
                continue
            if edge.confidence == GraphConfidence.INFERRED and not include_inferred:
                continue
            edges.append(edge)
            if len(edges) >= limit:
                break
        node_ids = {node_id}
        for e in edges:
            node_ids.add(e.source_id)
            node_ids.add(e.target_id)
        return [graph.nodes[i] for i in node_ids if i in graph.nodes], edges

    def dependents(
        self,
        graph: LoadedGraph,
        node_id: str,
        *,
        limit: int = 40,
        include_inferred: bool = True,
        include_ambiguous: bool = False,
    ) -> tuple[list[GraphNodeRef], list[GraphEdgeRef]]:
        edges: list[GraphEdgeRef] = []
        for edge in graph.inbound.get(node_id, []):
            if edge.confidence == GraphConfidence.AMBIGUOUS and not include_ambiguous:
                continue
            if edge.confidence == GraphConfidence.INFERRED and not include_inferred:
                continue
            edges.append(edge)
            if len(edges) >= limit:
                break
        node_ids = {node_id, *[e.source_id for e in edges]}
        return [graph.nodes[i] for i in node_ids if i in graph.nodes], edges

    def shortest_path(
        self,
        graph: LoadedGraph,
        source_id: str,
        target_id: str,
        *,
        undirected: bool = True,
        max_hops: int = 12,
    ) -> tuple[list[GraphNodeRef], list[GraphEdgeRef]]:
        if source_id not in graph.nodes or target_id not in graph.nodes:
            return [], []
        if source_id == target_id:
            return [graph.nodes[source_id]], []

        def adj(nid: str) -> Iterable[GraphEdgeRef]:
            yield from graph.outbound.get(nid, [])
            if undirected:
                yield from graph.inbound.get(nid, [])

        prev: dict[str, tuple[str, GraphEdgeRef] | None] = {source_id: None}
        q: deque[str] = deque([source_id])
        while q:
            cur = q.popleft()
            depth = 0
            walk = cur
            while prev[walk] is not None:
                walk = prev[walk][0]
                depth += 1
                if depth > max_hops:
                    break
            if depth > max_hops:
                continue
            for edge in adj(cur):
                nxt = edge.target_id if edge.source_id == cur else edge.source_id
                if nxt in prev:
                    continue
                # For directed outbound-only, skip reversed use unless undirected.
                if not undirected and edge.source_id != cur:
                    continue
                prev[nxt] = (cur, edge)
                if nxt == target_id:
                    q.clear()
                    break
                q.append(nxt)

        if target_id not in prev:
            return [], []
        nodes_rev: list[str] = [target_id]
        edges_rev: list[GraphEdgeRef] = []
        cur = target_id
        while prev[cur] is not None:
            parent, edge = prev[cur]
            edges_rev.append(edge)
            nodes_rev.append(parent)
            cur = parent
        nodes_rev.reverse()
        edges_rev.reverse()
        return [graph.nodes[i] for i in nodes_rev], edges_rev
