from __future__ import annotations

from pathlib import Path


def _catalog_text() -> str:
    root = Path(__file__).resolve().parents[2]
    return (root / "docs" / "TOOL_CATALOG.md").read_text(encoding="utf-8")


def test_developer_tools_are_canonical() -> None:
    text = _catalog_text()
    assert "`developer.plan.request`" in text
    assert "`developer.session.approve`" in text
    assert "L0" in text
    assert "L2" in text
    assert "plan_hash" in text
    assert "change_plan_id" in text
    assert "jarvis.source.request" in text
    assert "jarvis.propose_patch" in text
    assert "NO Tool IDs del broker" in text or "NO Tool IDs" in text


def test_no_developer_alias_tool_ids() -> None:
    text = _catalog_text()
    for banned in (
        "### `dev.plan`",
        "### `code.edit`",
        "### `git.apply`",
        "### `repo.patch`",
        "### `developer.patch.apply`",
    ):
        assert banned not in text
