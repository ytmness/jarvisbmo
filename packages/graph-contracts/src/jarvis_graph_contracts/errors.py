from __future__ import annotations

from enum import StrEnum


class GraphErrorCode(StrEnum):
    PROJECT_NOT_REGISTERED = "PROJECT_NOT_REGISTERED"
    PROJECT_DISABLED = "PROJECT_DISABLED"
    GRAPH_MISSING = "GRAPH_MISSING"
    GRAPH_STALE = "GRAPH_STALE"
    GRAPH_INVALID = "GRAPH_INVALID"
    GRAPH_BUILD_FAILED = "GRAPH_BUILD_FAILED"
    GRAPH_BUILDING = "GRAPH_BUILDING"
    GRAPHIFY_RUNTIME_NOT_INSTALLED = "GRAPHIFY_RUNTIME_NOT_INSTALLED"
    PATH_ESCAPE = "PATH_ESCAPE"
    NODE_NOT_FOUND = "NODE_NOT_FOUND"
    SOURCE_DENIED = "SOURCE_DENIED"
    SOURCE_REDACTED = "SOURCE_REDACTED"
    TIMEOUT = "TIMEOUT"
    CANCELLED = "CANCELLED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class GraphError(Exception):
    def __init__(self, code: GraphErrorCode | str, message: str = "") -> None:
        self.code = GraphErrorCode(code) if not isinstance(code, GraphErrorCode) else code
        self.message = message or self.code.value
        super().__init__(self.message)
