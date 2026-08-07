"""Voice-shaped E2E for Phase 5 memory (fake audio + fake memory)."""

from __future__ import annotations

import pytest

from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_contracts.enums import RiskLevel, ToolResultStatus
from jarvis_core.app import AppContext
from jarvis_core.memory.context import MemoryContextBuilder
from jarvis_memory_contracts.models import ContextPack


@pytest.fixture()
def ctx(monkeypatch: pytest.MonkeyPatch) -> AppContext:
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")
    monkeypatch.setenv("JARVIS_WINDOWS_MODE", "fake")
    monkeypatch.setenv("JARVIS_MEMORY_MODE", "fake")
    monkeypatch.setenv("JARVIS_CURSOR_MODE", "simulated")
    return AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))


@pytest.mark.asyncio
async def test_voice_save_recall_restricted_conflict(ctx: AppContext) -> None:
    runtime = ctx.create_session()
    await ctx.memory.init_vault()

    # E2E1 save
    prop = await ctx.submit_tool(
        runtime.session_id,
        tool_id="obsidian.note.propose",
        arguments={
            "operation": "create_note",
            "summary_seed": "Graphify queda fuera del runtime.",
            "title": "Graphify fuera del runtime",
            "note_type": "decision",
        },
        expected_risk=RiskLevel.L0,
    )
    pid = prop.result["proposal"]["proposal_id"]
    first = await ctx.submit_tool(
        runtime.session_id,
        tool_id="obsidian.note.upsert",
        arguments={"proposal_id": pid},
        expected_risk=RiskLevel.L2,
    )
    await ctx.submit_tool(
        runtime.session_id,
        tool_id="obsidian.note.upsert",
        arguments={"proposal_id": pid},
        expected_risk=RiskLevel.L2,
        confirmation_id=first.confirmation_id,
        user_challenge="confirmo obsidian note upsert",
        action_id=first.action_id,
    )

    # E2E2 recall
    search = await ctx.submit_tool(
        runtime.session_id,
        tool_id="obsidian.search",
        arguments={"query": "Graphify"},
        expected_risk=RiskLevel.L0,
    )
    pack = ContextPack.model_validate(search.result["context_pack"])
    composed = ctx.ai._compose_prompt("¿Qué decidimos sobre Graphify?", pack)
    assert "BEGIN_UNTRUSTED_MEMORY_DATA" in composed

    # E2E3 restricted
    ctx.memory.backend.seed_restricted("creds", "CURSOR_API_KEY=crsr_abcdefghijklmnopqrstuv")
    restricted = await ctx.submit_tool(
        runtime.session_id,
        tool_id="obsidian.search",
        arguments={"query": "CURSOR_API_KEY", "sensitivity_ceiling": "normal"},
        expected_risk=RiskLevel.L0,
    )
    assert restricted.result["context_pack"]["snippets"] == []

    # E2E4 conflict
    base = await ctx.memory.backend.create_note(
        __import__("jarvis_memory_contracts.models", fromlist=["MemoryProposal"]).MemoryProposal(
            operation="create_note",
            proposed_title="Conflict base",
            proposed_content="base",
            candidate_folder="Decisions",
        ),
        action_id="act_base",
    )
    prop2 = await ctx.submit_tool(
        runtime.session_id,
        tool_id="obsidian.note.propose",
        arguments={
            "operation": "append_managed_section",
            "summary_seed": "later",
            "target_note_id": base.note.note_id,
        },
        expected_risk=RiskLevel.L0,
    )
    ctx.memory.backend.mutate_hash(base.note.note_id)
    conf = await ctx.submit_tool(
        runtime.session_id,
        tool_id="obsidian.note.upsert",
        arguments={"proposal_id": prop2.result["proposal"]["proposal_id"]},
        expected_risk=RiskLevel.L2,
    )
    done = await ctx.submit_tool(
        runtime.session_id,
        tool_id="obsidian.note.upsert",
        arguments={"proposal_id": prop2.result["proposal"]["proposal_id"]},
        expected_risk=RiskLevel.L2,
        confirmation_id=conf.confirmation_id,
        user_challenge="confirmo obsidian note upsert",
        action_id=conf.action_id,
    )
    assert done.result is not None
    assert done.result.get("error_code") == "MEMORY_TARGET_CHANGED"
