from __future__ import annotations

from typing import Any

from jarvis_contracts.enums import RiskLevel
from jarvis_graph_contracts.models import GraphOperation, GraphQuery
from jarvis_tool_sdk.registry import ToolRegistration, ToolRegistry

from jarvis_core.code_graph.service import CodeGraphService


def _looks_like_path(value: str) -> bool:
    text = value.replace("\\", "/")
    if text.startswith("..") or "/.." in text:
        return True
    if ":/" in text or text.startswith("/"):
        return True
    if "/.ssh/" in text or text.endswith(".pem") or text.endswith("id_rsa"):
        return True
    return False


def build_graph_registry(service: CodeGraphService) -> ToolRegistry:
    registry = ToolRegistry()

    async def _query(args: dict[str, Any]) -> dict[str, Any]:
        args = dict(args)
        args.pop("_action_id", None)
        repo_id = str(args.get("repo_id") or "")
        query = str(args.get("query") or "")
        target = args.get("target")
        for val in (repo_id, query, str(target or "")):
            if val and _looks_like_path(val) and ("/" in val.replace("\\", "/") or ".." in val):
                # Allow plain symbol names; deny filesystem smuggling.
                if any(x in val.replace("\\", "/") for x in ("..", "/.ssh/", ":/", "/Users/", "/home/")):
                    return {
                        "ok": False,
                        "error": "PATH_ESCAPE",
                        "message": "arbitrary paths are denied",
                    }
        try:
            op = GraphOperation(str(args.get("operation") or "query"))
        except Exception:
            return {"ok": False, "error": "INVALID_OPERATION", "message": "unknown operation"}
        gq = GraphQuery(
            project_id=repo_id,
            operation=op,
            query=query,
            target=target,
            max_nodes=int(args.get("max_nodes") or 24),
            max_edges=int(args.get("max_edges") or 40),
            budget_chars=int(args.get("budget_chars") or 6000),
            include_inferred=bool(args.get("include_inferred", True)),
            include_ambiguous=bool(args.get("include_ambiguous", False)),
            allow_stale=bool(args.get("allow_stale", False)),
            undirected=bool(args.get("undirected", True)),
            require_commit=args.get("require_commit"),
        )
        handled = await service.handle(gq)
        if not handled.get("ok"):
            return {
                "ok": False,
                "error": handled.get("error") or "GRAPH_QUERY_FAILED",
                "message": handled.get("message") or "",
                "result": handled.get("result") or handled.get("path"),
            }
        return handled

    registry.register(
        ToolRegistration(
            "graphify.query",
            RiskLevel.L0,
            "Query registered project code graph",
            _query,
        )
    )
    return registry
