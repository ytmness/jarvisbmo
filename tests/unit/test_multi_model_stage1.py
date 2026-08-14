"""Stage 1 multi-model interfaces — offline fakes, no Gemini / mic / API keys."""

from __future__ import annotations

import asyncio

import pytest

from jarvis_ai_contracts.delegation import DelegatedTaskStatus
from jarvis_ai_contracts.episodic import ConsolidationAction, EpisodicEvent, EpisodicEventKind
from jarvis_ai_contracts.persona_profile import PersonaProfile
from jarvis_ai_contracts.task_routing import TaskRouteKind
from jarvis_ai_contracts.tool_intent import ToolIntentProposal
from jarvis_contracts.config import ConversationBackendKind, Environment, JarvisRuntimeConfig
from jarvis_core.ai.conversation_context_builder import ConversationContextBuilder
from jarvis_core.ai.intent_router import IntentRouter
from jarvis_core.ai.model_router import ModelRouter
from jarvis_core.ai.realtime import FakeRealtimeConversationBackend
from jarvis_core.app import AppContext
from jarvis_core.memory.episodic import FakeMemoryConsolidator, InMemoryEpisodicJournal


def _fake_cfg(**kwargs) -> JarvisRuntimeConfig:
    base = dict(
        environment=Environment.TEST,
        conversation_backend=ConversationBackendKind.FAKE_REALTIME,
    )
    base.update(kwargs)
    return JarvisRuntimeConfig(**base)


@pytest.fixture
def app_ctx(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_WINDOWS_MODE", "fake")
    monkeypatch.setenv("JARVIS_VISION_MODE", "fake")
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")
    monkeypatch.setenv("JARVIS_BROWSER_MODE", "fake")
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "test_multi_model_stage1.py")
    # Isolate sqlite under tmp
    root = tmp_path / "jarvis_root"
    (root / "data" / "database").mkdir(parents=True)
    (root / "data" / "logs").mkdir(parents=True)
    # Copy minimal config trees expected by windows registry if present
    import shutil
    from pathlib import Path

    src = Path(__file__).resolve().parents[2]
    for rel in ("config", "data/models"):
        s = src / rel
        if s.exists():
            d = root / rel
            if not d.exists():
                shutil.copytree(s, d, dirs_exist_ok=True)
    ctx = AppContext.create(root=root, config=_fake_cfg())
    return ctx


@pytest.mark.asyncio
async def test_route_calculator_deterministic(app_ctx):
    rt = app_ctx.create_session()
    out = await rt.conversation.run_text_turn("abre la calculadora")
    assert out["task_route"]["route_kind"] == TaskRouteKind.DETERMINISTIC.value
    assert out.get("tool_id") == "app.open" or out.get("route") == "fast_path"


@pytest.mark.asyncio
async def test_route_que_onda_realtime(app_ctx):
    rt = app_ctx.create_session()
    out = await rt.conversation.run_text_turn("qué onda")
    assert out["task_route"]["route_kind"] == TaskRouteKind.REALTIME_CONVERSATION.value
    assert out.get("route") == "realtime"
    assert out.get("backend_kind") == ConversationBackendKind.FAKE_REALTIME.value
    assert "aquí estoy" in (out.get("speak_text") or "").lower() or out.get("speak_text")


@pytest.mark.asyncio
async def test_route_race_browserservice_deep(app_ctx):
    rt = app_ctx.create_session()
    out = await rt.conversation.run_text_turn("hay un race condition en BrowserService")
    assert out["task_route"]["route_kind"] == TaskRouteKind.DEEP_REASONING.value
    assert out.get("status") == "delegated"
    assert out.get("delegated_task")
    await asyncio.sleep(0.05)
    assert rt.conversation.last_deep_result is not None
    assert rt.conversation.last_deep_result.status == DelegatedTaskStatus.COMPLETED


@pytest.mark.asyncio
async def test_delegated_task_concurrent_with_local_action(app_ctx):
    rt = app_ctx.create_session()
    deep = await rt.conversation.run_text_turn("revisa el race condition en BrowserService")
    assert deep["status"] == "delegated"
    running = [
        t
        for t in rt.conversation.active_tasks.values()
        if getattr(t.status, "value", t.status) == "RUNNING"
    ]
    assert running, "deep task should still be RUNNING"
    local = await rt.conversation.run_text_turn("abre la calculadora")
    assert local["task_route"]["route_kind"] == TaskRouteKind.DETERMINISTIC.value
    assert local.get("status") in {"completed", "partial", "confirmation_required"}
    await asyncio.sleep(0.05)
    assert rt.conversation.last_deep_result.status == DelegatedTaskStatus.COMPLETED


@pytest.mark.asyncio
async def test_tool_intent_only_via_broker(app_ctx):
    rt = app_ctx.create_session()
    mm = getattr(rt.conversation, "_multi_model", {})
    backend = mm.get("realtime_backend")
    assert isinstance(backend, FakeRealtimeConversationBackend)
    assert not hasattr(backend, "broker")
    assert not hasattr(backend, "windows")
    assert not hasattr(backend, "submit_tool")

    calls: list[dict] = []
    original = app_ctx.submit_tool

    async def _spy(session_id, **kwargs):
        calls.append({"session_id": session_id, **kwargs})
        return await original(session_id, **kwargs)

    app_ctx.submit_tool = _spy  # type: ignore[method-assign]
    # Conversational phrasing → REALTIME; Fake proposes ToolIntent; Core submits via broker.
    out = await rt.conversation.run_text_turn("puedes dejar el audio en 35")
    assert out["task_route"]["route_kind"] == TaskRouteKind.REALTIME_CONVERSATION.value
    assert out.get("tool_results"), "ToolIntent should execute via Core submit_tool"
    assert any(c.get("tool_id") == "audio.volume.set" for c in calls)
    assert all(c.get("tool_id") != "shell.exec" for c in calls)


@pytest.mark.asyncio
async def test_context_partition_realtime_vs_deep(app_ctx):
    rt = app_ctx.create_session()
    mm = getattr(rt.conversation, "_multi_model", {})
    builder: ConversationContextBuilder = mm["dispatcher"].context_builder
    persona: PersonaProfile = mm["persona_profile"]
    router = IntentRouter()
    model = ModelRouter(app_ctx.ai.catalog)
    conv = router.route("qué onda")
    tr = model.route_task(conv)
    rt_ctx = builder.build_realtime(
        session_id=rt.session_id,
        persona_profile=persona,
        decision=conv,
        task_route=tr,
        recent_turns=[("user", "hola"), ("assistant", "hola")],
    )
    assert "graph" not in rt_ctx.included
    assert "memory" not in rt_ctx.included
    assert "memory_full" not in rt_ctx.included
    assert "full_tool_catalog" not in rt_ctx.included
    assert "identity" in rt_ctx.included
    assert "soul" in rt_ctx.included

    deep_dec = router.route("hay un race condition en BrowserService")
    deep_tr = model.route_task(deep_dec)
    deep_ctx = builder.build_deep(
        session_id=rt.session_id,
        persona_profile=persona,
        decision=deep_dec,
        task_route=deep_tr,
        prompt="race BrowserService",
    )
    assert "task" in deep_ctx.included
    assert deep_ctx.graph_pack_present is True or "graph" in deep_ctx.included


@pytest.mark.asyncio
async def test_persona_stable_across_backend_kind(app_ctx, monkeypatch, tmp_path):
    rt_fake = app_ctx.create_session()
    p_fake = getattr(rt_fake.conversation, "_multi_model")["persona_profile"]

    monkeypatch.setenv("JARVIS_WINDOWS_MODE", "fake")
    monkeypatch.setenv("JARVIS_VISION_MODE", "fake")
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")
    from pathlib import Path
    import shutil

    root = Path(app_ctx.root)
    cfg = JarvisRuntimeConfig(
        environment=Environment.TEST,
        conversation_backend=ConversationBackendKind.CURRENT,
    )
    ctx2 = AppContext.create(root=root, config=cfg)
    rt_cur = ctx2.create_session()
    p_cur = getattr(rt_cur.conversation, "_multi_model")["persona_profile"]
    assert p_fake.identity.assistant_name == p_cur.identity.assistant_name == "Jarvis"
    assert p_fake.soul.to_block() == p_cur.soul.to_block()
    assert p_fake.identity.to_block() == p_cur.identity.to_block()


@pytest.mark.asyncio
async def test_episodic_not_durable_consolidator_proposals_only():
    journal = InMemoryEpisodicJournal(max_events=10)
    consolidator = FakeMemoryConsolidator()
    ev = await journal.append(
        EpisodicEvent(
            kind=EpisodicEventKind.PREFERENCE_HINT,
            summary="Prefiere respuestas cortas",
            session_id="ses_x",
        )
    )
    assert ev.event_id
    recent = await journal.list_recent(limit=5)
    assert len(recent) == 1
    # Not durable: no filesystem/obsidian write methods on journal.
    assert not hasattr(journal, "write_obsidian")
    assert not hasattr(journal, "persist")
    proposals = await consolidator.consolidate(recent)
    assert proposals
    assert proposals[0].action == ConsolidationAction.ADD
    assert not hasattr(consolidator, "write_memory")
    assert not hasattr(consolidator, "apply")


@pytest.mark.asyncio
async def test_e2e_text_sequence_with_fakes(app_ctx):
    rt = app_ctx.create_session()
    conv = rt.conversation
    a = await conv.run_text_turn("qué onda")
    b = await conv.run_text_turn("abre la calculadora")
    c = await conv.run_text_turn("hay un race condition en BrowserService")
    assert a["task_route"]["route_kind"] == TaskRouteKind.REALTIME_CONVERSATION.value
    assert b["task_route"]["route_kind"] == TaskRouteKind.DETERMINISTIC.value
    assert c["task_route"]["route_kind"] == TaskRouteKind.DEEP_REASONING.value
    assert len(conv.recent_turns) >= 2
    snap = conv.snapshot_session_context()
    assert snap["session_id"] == rt.session_id
    await asyncio.sleep(0.05)
    assert conv.last_deep_result is not None


def test_model_router_route_task_kinds(app_ctx):
    router = IntentRouter()
    model = ModelRouter(app_ctx.ai.catalog)
    assert model.route_task(router.route("abre la calculadora")).route_kind == TaskRouteKind.DETERMINISTIC
    assert model.route_task(router.route("qué onda")).route_kind == TaskRouteKind.REALTIME_CONVERSATION
    assert (
        model.route_task(router.route("hay un race condition en BrowserService")).route_kind
        == TaskRouteKind.DEEP_REASONING
    )


def test_tool_intent_proposal_is_provider_neutral():
    tip = ToolIntentProposal(
        session_id="ses_1",
        call_id="call_1",
        tool_id="audio.volume.set",
        arguments={"level": 10},
        source_backend="fake_realtime",
    )
    dumped = tip.model_dump(mode="json")
    assert "gemini" not in str(dumped).lower()
    assert dumped["tool_id"] == "audio.volume.set"


def test_default_backend_is_current():
    cfg = JarvisRuntimeConfig(environment=Environment.TEST)
    assert cfg.conversation_backend == ConversationBackendKind.CURRENT


def test_gemini_live_honored_in_loader(monkeypatch):
    monkeypatch.setenv("JARVIS_CONVERSATION_BACKEND", "gemini_live")
    from jarvis_contracts.config import load_runtime_config

    cfg = load_runtime_config()
    assert cfg.conversation_backend == ConversationBackendKind.GEMINI_LIVE
