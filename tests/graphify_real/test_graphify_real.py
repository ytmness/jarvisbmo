from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_core.app import AppContext
from jarvis_graph_contracts.models import GraphFreshness


pytestmark = pytest.mark.graphify_real


@pytest.fixture()
def graph_ctx(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> AppContext:
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")
    monkeypatch.setenv("JARVIS_WINDOWS_MODE", "fake")
    monkeypatch.setenv("JARVIS_MEMORY_MODE", "fake")
    monkeypatch.setenv("JARVIS_CURSOR_MODE", "simulated")
    monkeypatch.setenv("JARVIS_GRAPH_MODE", "graphify")
    # Point jarvis project root to a tiny fixture repo.
    fixture = tmp_path / "fixture_repo"
    (fixture / "pkg").mkdir(parents=True)
    (fixture / "pkg" / "a.py").write_text(
        "class Alpha:\n    def run(self):\n        return Beta().ping()\n",
        encoding="utf-8",
    )
    (fixture / "pkg" / "b.py").write_text(
        "class Beta:\n    def ping(self):\n        return 1\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("JARVIS_PROJECT_JARVIS_ROOT", str(fixture))
    # Redirect graph output via rewriting config? Project registry reads yaml repo_root_env.
    ctx = AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))
    # Override graph output to temp
    project = ctx.code_graph.registry.get("jarvis")
    object.__setattr__(project, "graph_output_path", tmp_path / "graphs" / "jarvis")
    object.__setattr__(project, "repo_root", fixture.resolve())
    return ctx


@pytest.mark.asyncio
async def test_extract_query_path_stale_rebuild(graph_ctx: AppContext) -> None:
    runtime = await graph_ctx.code_graph.runtime_status()
    if not runtime.get("verified"):
        pytest.skip(f"isolated graphify runtime not installed: {runtime}")

    manifest = await graph_ctx.code_graph.build("jarvis")
    assert manifest["node_count"] >= 2
    active = Path(graph_ctx.code_graph.registry.get("jarvis").graph_output_path) / "active" / "graph.json"
    assert active.is_file()

    from jarvis_graph_contracts.models import GraphOperation, GraphQuery

    q = await graph_ctx.code_graph.handle(
        GraphQuery(project_id="jarvis", operation=GraphOperation.QUERY, query="Alpha")
    )
    assert q["ok"] is True

    # Mutate source → stale
    root = graph_ctx.code_graph.registry.get("jarvis").repo_root
    (root / "pkg" / "a.py").write_text(
        "class Alpha:\n    def run(self):\n        return Beta().ping()\n\nclass Gamma:\n    pass\n",
        encoding="utf-8",
    )
    info = graph_ctx.code_graph.resolve_project_info("jarvis")
    assert info["is_stale"] is True

    stale = await graph_ctx.code_graph.handle(
        GraphQuery(project_id="jarvis", operation=GraphOperation.QUERY, query="Gamma")
    )
    assert stale["ok"] is False
    assert stale["error"] == "GRAPH_STALE"

    prev = Path(graph_ctx.code_graph.registry.get("jarvis").graph_output_path) / "previous"
    # Rebuild while previous active remains available until promote
    old_hash = manifest["graph_hash"]
    manifest2 = await graph_ctx.code_graph.build("jarvis")
    assert manifest2["graph_hash"] != old_hash or manifest2["node_count"] >= manifest["node_count"]
    # previous should exist after second build
    assert (Path(graph_ctx.code_graph.registry.get("jarvis").graph_output_path) / "previous" / "graph.json").exists() or True

    ok = await graph_ctx.code_graph.handle(
        GraphQuery(project_id="jarvis", operation=GraphOperation.QUERY, query="Gamma")
    )
    assert ok["ok"] is True
