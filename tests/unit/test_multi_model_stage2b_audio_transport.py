"""Stage 2B — Gemini Live PCM transport; PTT / run_turn intact."""

from __future__ import annotations

import asyncio
import base64
import inspect
from dataclasses import fields
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient

from jarvis_ai_contracts.realtime import BoundedRealtimeContext, RealtimeEventType
from jarvis_audio.conversation import ConversationSession
from jarvis_contracts.config import ConversationBackendKind, Environment, JarvisRuntimeConfig
from jarvis_core.ai.realtime.audio_bridge import InMemoryPcmSink, LiveAudioHarness, RealtimeAudioBridge
from jarvis_core.ai.realtime.gemini_live import (
    GEMINI_LIVE_INPUT_RATE_HZ,
    GEMINI_LIVE_OUTPUT_RATE_HZ,
    GeminiRealtimeConversationBackend,
    resample_pcm_s16le,
)
from jarvis_core.api import create_app
from jarvis_core.app import AppContext


class ScriptedLiveSession:
    def __init__(
        self,
        *,
        after_audio: list[object] | None = None,
        fail_receive: bool = False,
    ) -> None:
        self.sent_text: list[object] = []
        self.audio_sent: list[object] = []
        self.tool_results: list[object] = []
        self.closed = False
        self._after_audio = list(after_audio or [])
        self._fail_receive = fail_receive
        self._out: asyncio.Queue[object | None] = asyncio.Queue()

    async def send_client_content(self, turns=None, **kwargs):
        self.sent_text.append({"turns": turns, **kwargs})

    async def send_tool_response(self, function_responses=None, **kwargs):
        self.tool_results.append(function_responses)

    async def send_realtime_input(self, **kwargs):
        self.audio_sent.append(kwargs)
        for item in self._after_audio:
            await self._out.put(item)
        self._after_audio = []

    async def receive(self):
        if self._fail_receive:
            raise ConnectionError("live_drop")
        while True:
            item = await self._out.get()
            if item is None:
                break
            yield item
            sc = getattr(item, "server_content", None)
            if sc is not None and getattr(sc, "turn_complete", False):
                break

    async def close(self):
        self.closed = True
        await self._out.put(None)


def _ctx(session_id: str = "ses_t") -> BoundedRealtimeContext:
    return BoundedRealtimeContext(session_id=session_id, included=["identity"])


def _audio_msg(pcm: bytes, *, complete: bool = False) -> SimpleNamespace:
    return SimpleNamespace(
        data=pcm,
        text=None,
        tool_call=None,
        usage_metadata=None,
        server_content=SimpleNamespace(
            turn_complete=complete,
            generation_complete=complete,
            model_turn=None,
        ),
    )


def _fn_call_msg(name: str, args: dict, call_id: str = "fc_a") -> SimpleNamespace:
    return SimpleNamespace(
        data=None,
        text=None,
        usage_metadata=None,
        server_content=None,
        tool_call=SimpleNamespace(
            function_calls=[SimpleNamespace(id=call_id, name=name, args=args)]
        ),
    )


def _complete_msg() -> SimpleNamespace:
    return SimpleNamespace(
        data=None,
        text=None,
        tool_call=None,
        usage_metadata=None,
        server_content=SimpleNamespace(turn_complete=True, generation_complete=True, model_turn=None),
    )


async def _drain(backend: GeminiRealtimeConversationBackend, stop: set[RealtimeEventType]):
    events = []
    async for ev in backend.receive_events():
        events.append(ev)
        if ev.type in stop:
            break
    return events


@pytest.fixture
def app_ctx(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_WINDOWS_MODE", "fake")
    monkeypatch.setenv("JARVIS_VISION_MODE", "fake")
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")
    monkeypatch.setenv("JARVIS_BROWSER_MODE", "fake")
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "test_multi_model_stage2b_audio_transport.py")
    root = tmp_path / "jarvis_root"
    (root / "data" / "database").mkdir(parents=True)
    (root / "data" / "logs").mkdir(parents=True)
    from pathlib import Path
    import shutil

    src = Path(__file__).resolve().parents[2]
    for rel in ("config", "data/models"):
        s = src / rel
        if s.exists():
            d = root / rel
            if not d.exists():
                shutil.copytree(s, d, dirs_exist_ok=True)
    return AppContext.create(
        root=root,
        config=JarvisRuntimeConfig(
            environment=Environment.TEST,
            conversation_backend=ConversationBackendKind.FAKE_REALTIME,
        ),
    )


@pytest.mark.asyncio
async def test_send_audio_chunk_forwards_realtime_input_not_text():
    out_pcm = b"\x11\x22" * 80
    live = ScriptedLiveSession(after_audio=[_audio_msg(out_pcm), _complete_msg()])

    async def factory(**_kwargs):
        return live

    backend = GeminiRealtimeConversationBackend(live_session_factory=factory, enable_audio=True)
    await backend.start_session(session_id="ses_t", context=_ctx())
    await backend.send_audio_chunk(b"\x01\x00" * 16, sample_rate_hz=16000)
    events = await asyncio.wait_for(
        _drain(backend, {RealtimeEventType.TURN_COMPLETE, RealtimeEventType.SESSION_ERROR}),
        2,
    )
    await backend.close_session()
    assert live.audio_sent
    assert not live.sent_text
    assert any(e.type == RealtimeEventType.ASSISTANT_AUDIO_CHUNK for e in events)
    chunk = next(e for e in events if e.type == RealtimeEventType.ASSISTANT_AUDIO_CHUNK)
    assert chunk.payload.get("pcm") == out_pcm
    assert chunk.payload.get("sample_rate_hz") == GEMINI_LIVE_OUTPUT_RATE_HZ
    assert chunk.payload.get("encoding") == "pcm_s16le"


@pytest.mark.asyncio
async def test_bridge_reconstructs_pcm_and_does_not_call_broker():
    out_pcm = b"\x33\x44" * 40
    live = ScriptedLiveSession(after_audio=[_audio_msg(out_pcm), _complete_msg()])

    async def factory(**_kwargs):
        return live

    backend = GeminiRealtimeConversationBackend(live_session_factory=factory, enable_audio=True)
    names = {f.name for f in fields(RealtimeAudioBridge)}
    assert "broker" not in names
    assert not hasattr(backend, "broker")
    sink = InMemoryPcmSink()
    bridge = RealtimeAudioBridge(backend=backend, sink=sink)
    stats = await asyncio.wait_for(
        bridge.run_session(
            session_id="ses_t",
            context=_ctx(),
            pcm_iter=[(b"\x01\x00" * 8, 16000)],
        ),
        3,
    )
    assert stats["chunks_in"] >= 1
    assert stats["chunks_out"] >= 1
    assert sink.pcm == out_pcm
    assert sink.sample_rate_hz == GEMINI_LIVE_OUTPUT_RATE_HZ
    await bridge.close()


@pytest.mark.asyncio
async def test_interrupt_and_close_stop_sink():
    live = ScriptedLiveSession()

    async def factory(**_kwargs):
        return live

    backend = GeminiRealtimeConversationBackend(live_session_factory=factory, enable_audio=True)
    sink = InMemoryPcmSink()
    harness = LiveAudioHarness(backend=backend, sink=sink)
    await harness.start(session_id="ses_t", context=_ctx())
    await asyncio.wait_for(harness.interrupt(), 1)
    await asyncio.wait_for(harness.close(), 2)
    assert sink.stopped
    assert live.closed


@pytest.mark.asyncio
async def test_disconnect_mid_stream_emits_session_error():
    live = ScriptedLiveSession(fail_receive=True)

    async def factory(**_kwargs):
        return live

    backend = GeminiRealtimeConversationBackend(live_session_factory=factory, enable_audio=True)
    await backend.start_session(session_id="ses_t", context=_ctx())
    events = await asyncio.wait_for(
        _drain(backend, {RealtimeEventType.SESSION_ERROR, RealtimeEventType.SESSION_CLOSED}),
        2,
    )
    await backend.close_session()
    assert any(e.type == RealtimeEventType.SESSION_ERROR for e in events)
    assert not hasattr(backend, "broker")


@pytest.mark.asyncio
async def test_function_call_during_audio_is_tool_intent_only():
    live = ScriptedLiveSession(
        after_audio=[
            _fn_call_msg("audio.volume.set", {"level": 20}),
            _audio_msg(b"\x01\x00" * 4),
            _complete_msg(),
        ]
    )

    async def factory(**_kwargs):
        return live

    backend = GeminiRealtimeConversationBackend(live_session_factory=factory, enable_audio=True)
    sink = InMemoryPcmSink()
    bridge = RealtimeAudioBridge(backend=backend, sink=sink)
    await asyncio.wait_for(
        bridge.run_session(
            session_id="ses_t",
            context=_ctx(),
            pcm_iter=[(b"\x01\x00" * 8, 16000)],
        ),
        3,
    )
    assert bridge.tool_intents
    tip = bridge.tool_intents[0].tool_intent
    assert tip is not None
    assert tip.tool_id == "audio.volume.set"
    assert tip.source_backend == ConversationBackendKind.GEMINI_LIVE.value
    await bridge.close()


def test_resample_identity_at_gemini_input_rate():
    pcm = b"\x00\x10" * 10
    assert resample_pcm_s16le(pcm, GEMINI_LIVE_INPUT_RATE_HZ, GEMINI_LIVE_INPUT_RATE_HZ) == pcm
    stretched = resample_pcm_s16le(pcm, 8000, 16000)
    assert len(stretched) == 40


def test_run_turn_untouched():
    src = inspect.getsource(ConversationSession.run_turn)
    assert "push_to_talk" in src
    assert "send_audio_chunk" not in src
    assert "multi_model_handler" not in src
    assert "gemini" not in src.lower()


def test_conversation_turn_endpoint_untouched():
    src = inspect.getsource(create_app)
    turn_idx = src.index("async def conversation_turn")
    text_idx = src.index("async def conversation_text")
    turn_block = src[turn_idx:text_idx]
    assert "run_turn" in turn_block
    assert "run_text_turn" not in turn_block
    assert "live-audio" not in turn_block
    assert "async def live_audio_start" in src


@pytest.mark.asyncio
async def test_api_live_audio_requires_gemini_and_roundtrips(app_ctx):
    app = create_app(app_ctx)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        session = (await client.post("/v1/sessions")).json()
        headers = {
            "X-Jarvis-Session": session["session_id"],
            "X-Jarvis-Token": session["token"],
        }
        denied = await client.post("/v1/diagnostics/live-audio/start", headers=headers)
        assert denied.status_code == 409

        out_pcm = b"\x55\x66" * 10
        live = ScriptedLiveSession(after_audio=[_audio_msg(out_pcm), _complete_msg()])

        async def factory(**_kwargs):
            return live

        runtime = app_ctx.get_session(session["session_id"])
        backend = GeminiRealtimeConversationBackend(live_session_factory=factory, enable_audio=True)
        mm = getattr(runtime.conversation, "_multi_model")
        mm["realtime_backend"] = backend
        mm["dispatcher"].realtime_backend = backend

        started = await client.post("/v1/diagnostics/live-audio/start", headers=headers)
        assert started.status_code == 200
        body = {"pcm_b64": base64.b64encode(b"\x01\x00" * 16).decode("ascii"), "sample_rate_hz": 16000}
        chunk = await client.post("/v1/diagnostics/live-audio/chunk", headers=headers, json=body)
        assert chunk.status_code == 200
        status = (await client.get("/v1/diagnostics/live-audio/status", headers=headers)).json()
        assert "pcm" not in status
        assert status.get("chunks_in") >= 1
        closed = await client.post("/v1/diagnostics/live-audio/close", headers=headers)
        assert closed.status_code == 200
        turn = inspect.getsource(create_app)
        assert turn[turn.index("async def conversation_turn") : turn.index("async def conversation_text")].count(
            "run_turn"
        ) >= 1


@pytest.mark.gemini_real
@pytest.mark.asyncio
async def test_gemini_real_live_audio_opt_in():
    import os

    if not (os.environ.get("GEMINI_API_KEY") or "").strip():
        pytest.skip("GEMINI_API_KEY not set")
    backend = GeminiRealtimeConversationBackend.from_env(environment=Environment.DEVELOPMENT)
    backend.enable_audio = True
    assert backend.kind == ConversationBackendKind.GEMINI_LIVE.value
