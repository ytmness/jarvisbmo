from __future__ import annotations

from pathlib import Path


def _catalog_text() -> str:
    root = Path(__file__).resolve().parents[2]
    return (root / "docs" / "TOOL_CATALOG.md").read_text(encoding="utf-8")


def test_graphify_query_is_canonical_l0_tool() -> None:
    text = _catalog_text()
    assert "`graphify.query`" in text
    assert "graphify.refresh" in text
    assert "no se registran Tool IDs `graph.*" in text
    assert '"enum": ["query", "path", "explain", "neighbors", "dependents", "status"]' in text
    assert "repo_id" in text
    assert "project_id" in text
    assert "allow_stale" in text
    assert "include_inferred" in text
    assert "budget_chars" in text


def test_no_alias_tool_ids_documented_as_registered() -> None:
    text = _catalog_text()
    for banned in (
        "### `graphify.explain`",
        "### `graphify.path`",
        "### `graphify.refresh`",
        "### `graph.query`",
    ):
        assert banned not in text
