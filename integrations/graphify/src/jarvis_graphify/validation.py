from __future__ import annotations

import hashlib
from pathlib import Path

from jarvis_graph_contracts.errors import GraphError, GraphErrorCode
from jarvis_graphify.parser import GraphJsonReader, LoadedGraph


def validate_graph_file(path: Path, *, reader: GraphJsonReader | None = None) -> LoadedGraph:
    reader = reader or GraphJsonReader()
    graph = reader.load_path(path)
    if not graph.nodes:
        raise GraphError(GraphErrorCode.GRAPH_INVALID, "empty graph")
    return graph


def hash_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()
