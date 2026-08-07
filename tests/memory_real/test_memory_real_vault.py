"""Temporary Markdown vault tests — marker memory_real."""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_contracts.enums import RiskLevel, ToolResultStatus
from jarvis_core.app import AppContext
from jarvis_core.memory.actions import ActionRegistry
from jarvis_core.memory.index import MemoryIndex
from jarvis_core.memory.service import MemoryService
from jarvis_core.memory.tools import build_memory_registry
from jarvis_obsidian.backend import ObsidianMarkdownBackend
from jarvis_obsidian.vault import VaultLocator

pytestmark = pytest.mark.memory_real


@pytest.fixture()
def memory_stack(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    vault = tmp_path / "Jarvis Vault"
    monkeypatch.setenv("JARVIS_MEMORY_VAULT_PATH", str(vault))
    monkeypatch.setenv("JARVIS_MEMORY_MODE", "markdown")
    locator = VaultLocator(vault)
    undo = tmp_path / "undo"
    backend = ObsidianMarkdownBackend(locator, undo_dir=undo)
    index = MemoryIndex(tmp_path / "index.sqlite3")
    actions = ActionRegistry()
    service = MemoryService(backend=backend, index=index, action_registry=actions)
    return service, actions


@pytest.mark.asyncio
async def test_markdown_vault_lifecycle(memory_stack) -> None:
    service, actions = memory_stack
    init = await service.init_vault()
    assert init["initialized"] is True
    proposal = await service.propose(
        {
            "operation": "create_note",
            "summary_seed": "Graphify remains outside the runtime.",
            "title": "Graphify decision",
            "note_type": "decision",
        }
    )
    pid = proposal["proposal"]["proposal_id"]
    commit = await service.commit({"proposal_id": pid}, action_id="act_mem_1")
    assert commit["verification"] == "verified"
    note_id = commit["commit"]["note"]["note_id"]
    search = await service.search({"query": "Graphify"})
    assert search["results"]
    read = await service.read({"note_id": note_id, "include_body": True})
    assert "Graphify" in (read.get("body") or "")
    # conflict: mutate file then append with stale hash
    prop2 = await service.propose(
        {
            "operation": "append_managed_section",
            "summary_seed": "extra",
            "target_note_id": note_id,
            "managed_block_id": "decision-history",
        }
    )
    path = service.backend.locator.resolve_relative(commit["commit"]["note"]["relative_path"])
    path.write_text(path.read_text(encoding="utf-8") + "\nmanual\n", encoding="utf-8")
    stale = await service.commit({"proposal_id": prop2["proposal"]["proposal_id"]}, action_id="act_mem_2")
    assert stale.get("error_code") == "MEMORY_TARGET_CHANGED"
    # undo create when hash still matches won't work after manual edit — create fresh and undo
    proposal3 = await service.propose(
        {
            "operation": "create_note",
            "summary_seed": "ephemeral",
            "title": "Ephemeral",
            "note_type": "idea",
            "candidate_folder": "Ideas",
        }
    )
    c3 = await service.commit({"proposal_id": proposal3["proposal"]["proposal_id"]}, action_id="act_mem_3")
    undone = await service.undo({"action_id": "act_mem_3"})
    assert undone.get("undone") is True
