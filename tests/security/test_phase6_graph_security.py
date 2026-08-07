from __future__ import annotations

import ast
from pathlib import Path

from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_core.app import AppContext
from jarvis_graphify.runner import build_minimal_env


def test_no_graph_star_tool_ids_registered() -> None:
    ctx = AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))
    ids = ctx.registry.list_ids()
    assert "graphify.query" in ids
    assert not any(tid.startswith("graph.") for tid in ids)
    assert "graphify.refresh" not in ids


def test_graphify_backend_never_shell_true() -> None:
    root = Path(__file__).resolve().parents[2]
    files = list((root / "integrations" / "graphify" / "src").rglob("*.py"))
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                for kw in node.keywords:
                    if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                        raise AssertionError(f"shell=True in {path}")


def test_runner_env_has_query_log_disabled(tmp_path: Path) -> None:
    env = build_minimal_env(bin_dir=tmp_path)
    assert env["GRAPHIFY_QUERY_LOG_DISABLE"] == "1"
    assert "CURSOR_API_KEY" not in env
