"""Stage 1.5 — text path uses MultiModelDispatcher; PTT stays on run_turn."""

from __future__ import annotations

import asyncio
import inspect
import shutil
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from jarvis_ai_contracts.delegation import DelegatedTaskStatus
from jarvis_ai_contracts.task_routing import TaskRouteKind
from jarvis_ai_contracts.tool_intent import ToolIntentProposal
from jarvis_contracts.config import ConversationBackendKind, Environment, JarvisRuntimeConfig
from jarvis_core.api import create_app
from jarvis_core.app import AppContext
from jarvis_core.interactive import _text_turn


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
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "test_multi_model_stage15_text_path.py")
    root = tmp_path / "jarvis_root"
    (root / "data" / "database").mkdir(parents=True)
    (root / "data" / "logs").mkdir(parents=True)
    src = Path(__file__).resolve().parents[2]
    for rel in ("config", "data/models"):
        s = src / rel
        if s.exists():
            d = root / rel
            if not d.exists():
                shutil.copytree(s, d, dirs_exist_ok=True)
    return AppContext.create(root=root, config=_fake_cfg())


@pytest.mark.asyncio
async def test_text_turn_uses_dispatcher_three_routes(app_ctx):
    rt = app_ctx.create_session()
    det = await _text_turn(rt, "abre la calculadora")
    chat = await _text_turn(rt, "qué onda")
    deep = await _text_turn(rt, "hay un race condition en BrowserService")
    assert det["task_route"]["route_kind"] == TaskRouteKind.DETERMINISTIC.value
    assert chat["task_route"]["route_kind"] == TaskRouteKind.REALTIME_CONVERSATION.value
    assert deep["task_route"]["route_kind"] == TaskRouteKind.DEEP_REASONING.value
    assert "transcript" in det


@pytest.mark.asyncio
async def test_run_turn_does_not_call_multi_model_handler(app_ctx):
    rt = app_ctx.create_session()
    conv = rt.conversation
    src = inspect.getsource(conv.run_turn)
    assert "multi_model_handler" not in src
    assert "push_to_talk" in src
    called = {"n": 0}
    orig = conv.multi_model_handler

    async def spy(text: str):
        called["n"] += 1
        return await orig(text)

    conv.multi_model_handler = spy
    await conv.run_text_turn("qué onda")
    assert called["n"] == 1


def test_multi_model_wiring_failure_is_logged_and_raises_in_test():
    src = inspect.getsource(AppContext.create_session)
    assert 'logging.getLogger("jarvis").exception("multi-model wiring failed")' in src
    assert "DEVELOPMENT" in src and "TEST" in src
    assert "raise" in src


def test_conversation_turn_endpoint_stays_on_run_turn():
    src = inspect.getsource(create_app)
    turn_idx = src.index("async def conversation_turn")
    text_idx = src.index("async def conversation_text")
    turn_block = src[turn_idx:text_idx]
    assert "run_turn" in turn_block
    assert "run_text_turn" not in turn_block
    text_block = src[text_idx : text_idx + 1600]
    assert "run_text_turn" in text_block


@pytest.mark.asyncio
async def test_deterministic_handler_none_falls_back_to_realtime(app_ctx):
    rt = app_ctx.create_session()
    disp = getattr(rt.conversation, "_multi_model")["dispatcher"]

    async def none_handler(_text: str):
        return None

    disp.intent_handler = none_handler
    out = await rt.conversation.run_text_turn("abre la calculadora")
    assert out.get("deterministic_fallback") is True
    assert out.get("route") == "realtime"
    assert out.get("speak_text") != "Listo."


@pytest.mark.asyncio
async def test_api_conversation_text_uses_dispatcher(app_ctx):
    app = create_app(app_ctx)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        session = (await client.post("/v1/sessions")).json()
        headers = {
            "X-Jarvis-Session": session["session_id"],
            "X-Jarvis-Token": session["token"],
        }
        res = await client.post(
            "/v1/conversation/text",
            headers=headers,
            json={"text": "qué onda"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["task_route"]["route_kind"] == TaskRouteKind.REALTIME_CONVERSATION.value


@pytest.mark.asyncio
async def test_tool_intent_uses_registry_risk_l2(app_ctx):
    rt = app_ctx.create_session()
    disp = getattr(rt.conversation, "_multi_model")["dispatcher"]
    assert not hasattr(disp.realtime_backend, "broker")
    proposal = ToolIntentProposal(
        session_id=rt.session_id,
        call_id="call_l2",
        tool_id="diagnostics.require_confirmation",
        arguments={"message": "x"},
        source_backend="fake_realtime",
    )
    result = await disp._execute_tool_intent(proposal)
    assert result["status"] == "confirmation_required"
    assert disp._risk_for_tool("diagnostics.require_confirmation").value == "L2"


@pytest.mark.asyncio
async def test_complete_task_removes_from_active_tasks(app_ctx):
    rt = app_ctx.create_session()
    out = await rt.conversation.run_text_turn("hay un race condition en BrowserService")
    assert out["status"] == "delegated"
    running = [
        t
        for t in rt.conversation.active_tasks.values()
        if getattr(t.status, "value", t.status) == "RUNNING"
    ]
    assert running
    task_id = running[0].task_id
    await asyncio.sleep(0.05)
    assert rt.conversation.last_deep_result is not None
    assert rt.conversation.last_deep_result.status == DelegatedTaskStatus.COMPLETED
    assert task_id not in rt.conversation.active_tasks


@pytest.mark.asyncio
async def test_deterministic_remembers_turns(app_ctx):
    rt = app_ctx.create_session()
    before = len(rt.conversation.recent_turns)
    await rt.conversation.run_text_turn("abre la calculadora")
    assert len(rt.conversation.recent_turns) >= before + 2


@pytest.mark.asyncio
async def test_text_turn_appends_episodic_without_transcript(app_ctx):
    rt = app_ctx.create_session()
    journal = getattr(rt.conversation, "episodic_journal", None)
    assert journal is not None
    await rt.conversation.run_text_turn("qué onda")
    recent = await journal.list_recent(limit=5)
    assert recent
    blob = " ".join(ev.summary for ev in recent).lower()
    assert "qué onda" not in blob
    assert "pcm" not in blob
