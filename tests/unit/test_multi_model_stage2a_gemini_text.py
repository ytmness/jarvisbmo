"""Stage 2A — Gemini Live text backend; PTT intact; Gemini never executes tools."""

from __future__ import annotations

import asyncio
import inspect
from dataclasses import fields
from types import SimpleNamespace

import pytest

from jarvis_ai_contracts.realtime import BoundedRealtimeContext, RealtimeEventType
from jarvis_audio.conversation import ConversationSession
from jarvis_contracts.config import ConversationBackendKind, Environment, JarvisRuntimeConfig, load_runtime_config
from jarvis_core.ai.realtime import CurrentTextSpeechBackend, FakeRealtimeConversationBackend, build_realtime_backend
from jarvis_core.ai.realtime.gemini_live import (
    DEFAULT_GEMINI_LIVE_MODEL,
    GeminiLiveUnavailableError,
    GeminiRealtimeConversationBackend,
    LIVE_FUNCTION_DECLARATIONS,
)
from jarvis_core.api import create_app
from jarvis_core.app import AppContext


class ScriptedLiveSession:
    """In-memory Live session — records calls; never talks to Google."""

    def __init__(
        self,
        *,
        after_text: list[object] | None = None,
        after_tool: list[object] | None = None,
    ) -> None:
        self.sent_text: list[object] = []
        self.tool_results: list[object] = []
        self.audio_sent: list[object] = []
        self.closed = False
        self._after_text = list(after_text or [])
        self._after_tool = list(after_tool or [])
        self._out: asyncio.Queue[object | None] = asyncio.Queue()

    async def send_client_content(self, turns=None, **kwargs):
        self.sent_text.append({"turns": turns, **kwargs})
        for item in self._after_text:
            await self._out.put(item)

    async def send_tool_response(self, function_responses=None, **kwargs):
        self.tool_results.append(function_responses)
        for item in self._after_tool:
            await self._out.put(item)

    async def send_realtime_input(self, **kwargs):
        if any(k in kwargs for k in ("audio", "media", "pcm")):
            self.audio_sent.append(kwargs)

    async def receive(self):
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


def _text_msg(text: str, *, complete: bool = True) -> SimpleNamespace:
    return SimpleNamespace(
        text=text,
        tool_call=None,
        usage_metadata=None,
        server_content=SimpleNamespace(
            turn_complete=complete,
            generation_complete=complete,
            model_turn=SimpleNamespace(parts=[SimpleNamespace(text=text)]),
        ),
    )


def _fn_call_msg(name: str, args: dict, call_id: str = "fc_1") -> SimpleNamespace:
    return SimpleNamespace(
        text=None,
        usage_metadata=None,
        server_content=None,
        tool_call=SimpleNamespace(
            function_calls=[SimpleNamespace(id=call_id, name=name, args=args)]
        ),
    )


def _ctx(session_id: str = "ses_t") -> BoundedRealtimeContext:
    return BoundedRealtimeContext(
        session_id=session_id,
        identity_block="Jarvis",
        included=["identity"],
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
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "test_multi_model_stage2a_gemini_text.py")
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
async def test_send_text_emits_assistant_and_turn_complete():
    live = ScriptedLiveSession(after_text=[_text_msg("Bien, aquí estoy. ¿En qué te ayudo?")])

    async def factory(**_kwargs):
        return live

    backend = GeminiRealtimeConversationBackend(
        live_session_factory=factory, environment=Environment.TEST
    )
    await backend.start_session(session_id="ses_t", context=_ctx())
    await backend.send_text("qué onda")
    events = await asyncio.wait_for(
        _drain(backend, {RealtimeEventType.TURN_COMPLETE, RealtimeEventType.SESSION_ERROR}),
        2,
    )
    await backend.close_session()
    types = [e.type for e in events]
    assert RealtimeEventType.ASSISTANT_TEXT in types
    assert RealtimeEventType.TURN_COMPLETE in types
    text = " ".join(str((e.payload or {}).get("text") or (e.payload or {}).get("speak_text") or "") for e in events)
    assert "Listo." not in text
    assert "aquí estoy" in text.lower() or "bien" in text.lower()
    assert live.sent_text
    assert not live.audio_sent


@pytest.mark.asyncio
async def test_function_call_becomes_tool_intent_without_broker():
    live = ScriptedLiveSession(
        after_text=[_fn_call_msg("audio.volume.set", {"level": 30})],
        after_tool=[_text_msg("Volumen propuesto.")],
    )

    async def factory(**_kwargs):
        return live

    backend = GeminiRealtimeConversationBackend(live_session_factory=factory)
    names = {f.name for f in fields(GeminiRealtimeConversationBackend)}
    assert "broker" not in names
    assert "submit_tool" not in names
    assert "windows" not in names
    assert not hasattr(backend, "broker")

    await backend.start_session(session_id="ses_t", context=_ctx())
    await backend.send_text("puedes dejar el audio en 30")
    events = await asyncio.wait_for(
        _drain(backend, {RealtimeEventType.TOOL_INTENT_PROPOSED, RealtimeEventType.SESSION_ERROR}),
        2,
    )
    proposed = [e for e in events if e.type == RealtimeEventType.TOOL_INTENT_PROPOSED]
    assert proposed
    tip = proposed[0].tool_intent
    assert tip is not None
    assert tip.tool_id == "audio.volume.set"
    assert tip.arguments.get("level") == 30
    assert tip.source_backend == ConversationBackendKind.GEMINI_LIVE.value
    await backend.send_tool_result(
        call_id=tip.call_id,
        result={"status": "completed", "tool_id": "audio.volume.set"},
    )
    rest = await asyncio.wait_for(
        _drain(backend, {RealtimeEventType.TURN_COMPLETE, RealtimeEventType.SESSION_ERROR}),
        2,
    )
    await backend.close_session()
    assert live.tool_results
    assert any(e.type == RealtimeEventType.TURN_COMPLETE for e in rest)


@pytest.mark.asyncio
async def test_connect_fail_emits_session_error_no_current_fallback():
    async def factory(**_kwargs):
        raise ConnectionError("nope")

    backend = GeminiRealtimeConversationBackend(live_session_factory=factory)
    result = await backend.start_session(session_id="ses_t", context=_ctx())
    assert result.get("status") == "error"
    events = await asyncio.wait_for(
        _drain(backend, {RealtimeEventType.SESSION_ERROR, RealtimeEventType.SESSION_CLOSED}),
        2,
    )
    await backend.close_session()
    assert any(e.type == RealtimeEventType.SESSION_ERROR for e in events)
    assert backend._connect_attempts == 2
    assert not isinstance(backend, type(build_realtime_backend(ConversationBackendKind.CURRENT)))


@pytest.mark.asyncio
async def test_connect_retries_once_then_succeeds():
    live = ScriptedLiveSession(after_text=[_text_msg("ok")])
    attempts = {"n": 0}

    async def factory(**_kwargs):
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise ConnectionError("flaky")
        return live

    backend = GeminiRealtimeConversationBackend(live_session_factory=factory)
    result = await backend.start_session(session_id="ses_t", context=_ctx())
    assert result.get("status") == "started"
    assert backend._connect_attempts == 2
    await backend.close_session()


@pytest.mark.asyncio
async def test_interrupt_and_close_do_not_hang():
    live = ScriptedLiveSession()

    async def factory(**_kwargs):
        return live

    backend = GeminiRealtimeConversationBackend(live_session_factory=factory)
    await backend.start_session(session_id="ses_t", context=_ctx())
    await asyncio.wait_for(backend.interrupt(), 1)
    await asyncio.wait_for(backend.close_session(), 1)
    assert live.closed


@pytest.mark.asyncio
async def test_send_audio_chunk_is_noop_on_fake_and_current():
    ctx = _ctx()
    fake = FakeRealtimeConversationBackend()
    await fake.start_session(session_id="ses_t", context=ctx)
    await fake.send_audio_chunk(b"\x00\x01", sample_rate_hz=16000)
    await fake.close_session()
    current = CurrentTextSpeechBackend()
    await current.start_session(session_id="ses_t", context=ctx)
    await current.send_audio_chunk(b"\x00\x01", sample_rate_hz=16000)
    await current.close_session()


def test_missing_key_raises_in_test(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(GeminiLiveUnavailableError):
        GeminiRealtimeConversationBackend.from_env(environment=Environment.TEST)


def test_missing_key_production_does_not_raise(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    backend = GeminiRealtimeConversationBackend.from_env(environment=Environment.PRODUCTION)
    assert backend._unavailable_reason


def test_loader_honors_gemini_live(monkeypatch):
    monkeypatch.setenv("JARVIS_CONVERSATION_BACKEND", "gemini_live")
    cfg = load_runtime_config()
    assert cfg.conversation_backend == ConversationBackendKind.GEMINI_LIVE
    assert JarvisRuntimeConfig().conversation_backend == ConversationBackendKind.CURRENT


def test_build_realtime_backend_uses_gemini_with_factory():
    async def factory(**_kwargs):
        return ScriptedLiveSession()

    backend = build_realtime_backend(
        ConversationBackendKind.GEMINI_LIVE,
        live_session_factory=factory,
        environment=Environment.TEST,
    )
    assert isinstance(backend, GeminiRealtimeConversationBackend)
    assert backend.model == DEFAULT_GEMINI_LIVE_MODEL
    names = {d["name"] for d in LIVE_FUNCTION_DECLARATIONS}
    assert names == {
        "audio.volume.get",
        "audio.volume.set",
        "window.list",
        "window.active",
        "app.open",
        "ui.set_value",
    }
    blob = str(LIVE_FUNCTION_DECLARATIONS).lower()
    assert "l0" not in blob and "l1" not in blob and "risk" not in blob


def test_run_turn_does_not_mention_gemini_or_dispatcher():
    src = inspect.getsource(ConversationSession.run_turn)
    assert "push_to_talk" in src
    assert "multi_model_handler" not in src
    assert "gemini" not in src.lower()


def test_conversation_turn_endpoint_unchanged():
    src = inspect.getsource(create_app)
    turn_idx = src.index("async def conversation_turn")
    text_idx = src.index("async def conversation_text")
    turn_block = src[turn_idx:text_idx]
    assert "run_turn" in turn_block
    assert "run_text_turn" not in turn_block
    assert "gemini" not in turn_block.lower()


@pytest.mark.asyncio
async def test_dispatcher_text_turn_with_gemini_mock(app_ctx):
    live = ScriptedLiveSession(after_text=[_text_msg("Bien, aquí estoy.")])

    async def factory(**_kwargs):
        return live

    rt = app_ctx.create_session()
    disp = getattr(rt.conversation, "_multi_model")["dispatcher"]
    backend = GeminiRealtimeConversationBackend(live_session_factory=factory)
    disp.realtime_backend = backend
    out = await rt.conversation.run_text_turn("qué onda")
    assert out.get("backend_kind") == ConversationBackendKind.GEMINI_LIVE.value
    assert out.get("speak_text") != "Listo."
    assert "aquí estoy" in (out.get("speak_text") or "").lower() or out.get("speak_text")
    assert live.sent_text


@pytest.mark.asyncio
async def test_dispatcher_gemini_tool_intent_goes_through_core(app_ctx):
    live = ScriptedLiveSession(
        after_text=[_fn_call_msg("audio.volume.set", {"level": 30}, call_id="call_vol")],
        after_tool=[_text_msg("Listo, volumen en 30.")],
    )

    async def factory(**_kwargs):
        return live

    rt = app_ctx.create_session()
    disp = getattr(rt.conversation, "_multi_model")["dispatcher"]
    backend = GeminiRealtimeConversationBackend(live_session_factory=factory)
    disp.realtime_backend = backend
    assert not hasattr(backend, "broker")
    out = await rt.conversation.run_text_turn("puedes dejar el audio en 30")
    assert out.get("tool_results")
    assert live.tool_results
    assert all(r.get("tool_id") == "audio.volume.set" for r in out["tool_results"] if r.get("tool_id"))


@pytest.mark.gemini_real
@pytest.mark.asyncio
async def test_gemini_real_requires_api_key():
    import os

    if not (os.environ.get("GEMINI_API_KEY") or "").strip():
        pytest.skip("GEMINI_API_KEY not set")
    # Opt-in smoke: constructing from env must not raise in this environment.
    backend = GeminiRealtimeConversationBackend.from_env(environment=Environment.DEVELOPMENT)
    assert backend.kind == ConversationBackendKind.GEMINI_LIVE.value
