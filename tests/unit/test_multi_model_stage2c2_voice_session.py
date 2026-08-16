"""Stage 2C.2 — persistent live voice session + Core tool loop."""

from __future__ import annotations

import asyncio
import inspect
from dataclasses import fields

import pytest
from httpx import ASGITransport, AsyncClient

from jarvis_ai_contracts.realtime import BoundedRealtimeContext, RealtimeConversationEvent, RealtimeEventType
from jarvis_ai_contracts.tool_intent import ToolIntentProposal
from jarvis_audio.conversation import ConversationSession
from jarvis_audio.fakes import FakeRealtimePcmPlaybackSink, FakeRealtimePcmSource
from jarvis_contracts.config import ConversationBackendKind, Environment, JarvisRuntimeConfig
from jarvis_contracts.enums import RiskLevel
from jarvis_core.ai.realtime.gemini_live import GeminiRealtimeConversationBackend
from jarvis_core.ai.realtime.voice_session import RealtimeVoiceSession
from jarvis_core.api import create_app
from jarvis_core.app import AppContext


class ScriptedVoiceBackend:
    kind = "fake_realtime"

    def __init__(self) -> None:
        self.audio_in: list[tuple[bytes, int]] = []
        self.tool_results: list[dict] = []
        self.interrupt_calls = 0
        self.started = False
        self.closed = False
        self.enable_audio = False
        self._q: asyncio.Queue[RealtimeConversationEvent | None] = asyncio.Queue()
        self._session_id = "ses_t"

    async def start_session(self, *, session_id: str, context: BoundedRealtimeContext) -> dict:
        self.started = True
        self._session_id = session_id
        await self._q.put(
            RealtimeConversationEvent(
                type=RealtimeEventType.SESSION_STARTED,
                session_id=session_id,
                payload={"kind": self.kind},
            )
        )
        return {"status": "started", "session_id": session_id, "kind": self.kind}

    async def send_audio_chunk(self, pcm: bytes, *, sample_rate_hz: int) -> None:
        self.audio_in.append((bytes(pcm), int(sample_rate_hz)))

    async def send_text(self, text: str) -> None:
        _ = text

    def receive_events(self):
        return self._iter()

    async def _iter(self):
        while True:
            item = await self._q.get()
            if item is None:
                break
            yield item

    def emit(self, ev: RealtimeConversationEvent) -> None:
        self._q.put_nowait(ev)

    async def send_tool_result(self, *, call_id: str, result: dict) -> None:
        self.tool_results.append({"call_id": call_id, "result": result})

    async def interrupt(self) -> None:
        self.interrupt_calls += 1
        await self._q.put(
            RealtimeConversationEvent(
                type=RealtimeEventType.INTERRUPTED,
                session_id=self._session_id,
                payload={"reason": "client_interrupt"},
            )
        )

    async def close_session(self) -> None:
        self.closed = True
        await self._q.put(None)


@pytest.fixture
def app_ctx(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_WINDOWS_MODE", "fake")
    monkeypatch.setenv("JARVIS_VISION_MODE", "fake")
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")
    monkeypatch.setenv("JARVIS_BROWSER_MODE", "fake")
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "test_multi_model_stage2c2_voice_session.py")
    root = tmp_path / "jarvis_root"
    (root / "data" / "database").mkdir(parents=True)
    (root / "data" / "logs").mkdir(parents=True)
    from pathlib import Path
    import shutil

    src = Path(__file__).resolve().parents[2]
    cfg = src / "config"
    if cfg.exists():
        shutil.copytree(cfg, root / "config", dirs_exist_ok=True)
    return AppContext.create(
        root=root,
        config=JarvisRuntimeConfig(
            environment=Environment.TEST,
            conversation_backend=ConversationBackendKind.FAKE_REALTIME,
        ),
    )


def _audio_ev(pcm: bytes, sid: str = "ses_t") -> RealtimeConversationEvent:
    return RealtimeConversationEvent(
        type=RealtimeEventType.ASSISTANT_AUDIO_CHUNK,
        session_id=sid,
        payload={"pcm": pcm, "sample_rate_hz": 24000},
    )


def _tool_ev(tool_id: str, args: dict, sid: str, call_id: str = "call_1") -> RealtimeConversationEvent:
    proposal = ToolIntentProposal(
        session_id=sid,
        call_id=call_id,
        tool_id=tool_id,
        arguments=args,
        source_backend="fake_realtime",
    )
    return RealtimeConversationEvent(
        type=RealtimeEventType.TOOL_INTENT_PROPOSED,
        session_id=sid,
        payload={"call_id": call_id, "tool_id": tool_id},
        tool_intent=proposal,
    )


@pytest.mark.asyncio
async def test_start_starts_backend_capture_and_receive(app_ctx):
    rt = app_ctx.create_session()
    backend = ScriptedVoiceBackend()
    src = FakeRealtimePcmSource(pending=[(b"\x01\x00" * 8, 16000)], hold_open=True)
    sink = FakeRealtimePcmPlaybackSink()
    mm = getattr(rt.conversation, "_multi_model")
    session = RealtimeVoiceSession(
        backend=backend,
        source=src,
        sink=sink,
        dispatcher=mm["dispatcher"],
        conversation=rt.conversation,
        persona_profile=mm.get("persona_profile"),
        context_builder=mm["dispatcher"].context_builder,
    )
    await session.start()
    await asyncio.sleep(0.05)
    assert backend.started
    assert src.started
    assert session.capture_started
    assert session.receive_started
    assert session.is_active
    await session.stop()
    assert src.released
    assert sink.released
    assert backend.closed


@pytest.mark.asyncio
async def test_function_call_goes_through_core_broker(app_ctx):
    rt = app_ctx.create_session()
    backend = ScriptedVoiceBackend()
    src = FakeRealtimePcmSource(hold_open=True)
    sink = FakeRealtimePcmPlaybackSink()
    mm = getattr(rt.conversation, "_multi_model")
    session = RealtimeVoiceSession(
        backend=backend,
        source=src,
        sink=sink,
        dispatcher=mm["dispatcher"],
        conversation=rt.conversation,
    )
    await session.start()
    sid = rt.session_id
    backend.emit(_audio_ev(b"\x11\x11", sid))
    backend.emit(_tool_ev("diagnostics.echo", {"message": "hi"}, sid))
    backend.emit(_audio_ev(b"\x22\x22", sid))
    backend.emit(RealtimeConversationEvent(type=RealtimeEventType.TURN_COMPLETE, session_id=sid, payload={}))
    await asyncio.sleep(0.15)
    assert session.is_active
    assert backend.tool_results
    assert backend.tool_results[0]["result"]["status"] in {"completed", "ok"}
    assert session.tool_count == 1
    assert sink.pcm  # audio before and after tool
    await session.stop()


@pytest.mark.asyncio
async def test_gemini_backend_still_has_no_broker():
    names = {f.name for f in fields(GeminiRealtimeConversationBackend)}
    assert "broker" not in names
    assert "submit_tool" not in names
    src = inspect.getsource(GeminiRealtimeConversationBackend)
    assert "ToolBroker" not in src
    assert "submit_tool" not in src or "NO broker" in src


@pytest.mark.asyncio
async def test_l2_does_not_execute_before_confirmation(app_ctx):
    rt = app_ctx.create_session()
    backend = ScriptedVoiceBackend()
    src = FakeRealtimePcmSource(hold_open=True)
    sink = FakeRealtimePcmPlaybackSink()
    mm = getattr(rt.conversation, "_multi_model")
    executed = {"n": 0}

    async def confirm_exec(pending, decision):
        executed["n"] += 1
        return {"status": "completed"}

    session = RealtimeVoiceSession(
        backend=backend,
        source=src,
        sink=sink,
        dispatcher=mm["dispatcher"],
        conversation=rt.conversation,
        confirm_executor=confirm_exec,
    )
    await session.start()
    sid = rt.session_id
    backend.emit(_tool_ev("diagnostics.require_confirmation", {"message": "x"}, sid, call_id="call_l2"))
    await asyncio.sleep(0.15)
    assert session.phase == "pending_confirm"
    assert executed["n"] == 0
    assert not backend.tool_results
    out = await session.provide_confirmation("sí")
    assert executed["n"] == 1
    assert backend.tool_results
    assert out["status"] == "completed"
    await session.stop()


@pytest.mark.asyncio
async def test_l3_l4_denied_no_execution(app_ctx):
    rt = app_ctx.create_session()
    disp = getattr(rt.conversation, "_multi_model")["dispatcher"]
    from jarvis_tool_sdk.registry import ToolRegistration

    old = app_ctx.registry.get("diagnostics.echo")
    assert old is not None
    ran = {"n": 0}

    async def wrapped(args):
        ran["n"] += 1
        return await old.handler(args)

    app_ctx.registry._tools["diagnostics.echo"] = ToolRegistration(
        tool_id=old.tool_id,
        risk=RiskLevel.L4,
        description=old.description,
        handler=wrapped,
        diagnostic=old.diagnostic,
    )
    proposal = ToolIntentProposal(
        session_id=rt.session_id,
        call_id="call_l4",
        tool_id="diagnostics.echo",
        arguments={"message": "nope"},
        source_backend="fake_realtime",
    )
    result = await disp.execute_tool_intent(proposal)
    assert ran["n"] == 0
    assert result["status"] in {"denied", "failed", "rejected", "policy_denied"}


@pytest.mark.asyncio
async def test_mixed_stream_keeps_session_alive(app_ctx):
    rt = app_ctx.create_session()
    backend = ScriptedVoiceBackend()
    src = FakeRealtimePcmSource(hold_open=True)
    sink = FakeRealtimePcmPlaybackSink()
    mm = getattr(rt.conversation, "_multi_model")
    session = RealtimeVoiceSession(
        backend=backend,
        source=src,
        sink=sink,
        dispatcher=mm["dispatcher"],
        conversation=rt.conversation,
    )
    await session.start()
    sid = rt.session_id
    backend.emit(_audio_ev(b"aa", sid))
    backend.emit(_audio_ev(b"bb", sid))
    backend.emit(_tool_ev("system.get_status", {}, sid))
    await asyncio.sleep(0.1)
    backend.emit(_audio_ev(b"cc", sid))
    backend.emit(RealtimeConversationEvent(type=RealtimeEventType.TURN_COMPLETE, session_id=sid, payload={}))
    await asyncio.sleep(0.1)
    assert session.is_active
    assert backend.tool_results
    assert not backend.closed
    await session.stop()


@pytest.mark.asyncio
async def test_api_live_requires_gemini(app_ctx):
    app = create_app(app_ctx)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        session = (await client.post("/v1/sessions")).json()
        headers = {
            "X-Jarvis-Session": session["session_id"],
            "X-Jarvis-Token": session["token"],
        }
        denied = await client.post("/v1/conversation/live/start", headers=headers)
        assert denied.status_code == 409
        idle = await client.get("/v1/conversation/live/status", headers=headers)
        assert idle.json()["status"] == "idle"


def test_run_turn_still_phase10():
    src = inspect.getsource(ConversationSession.run_turn)
    assert "push_to_talk" in src
    assert "RealtimeVoiceSession" not in src
