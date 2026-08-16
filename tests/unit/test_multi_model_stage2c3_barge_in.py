"""Stage 2C.3 — barge-in, stale PCM drop, sleep cleanup."""

from __future__ import annotations

import asyncio

import pytest

from jarvis_ai_contracts.realtime import BoundedRealtimeContext, RealtimeConversationEvent, RealtimeEventType
from jarvis_audio.fakes import FakeRealtimePcmPlaybackSink, FakeRealtimePcmSource
from jarvis_contracts.config import ConversationBackendKind, Environment, JarvisRuntimeConfig
from jarvis_core.ai.realtime.gemini_live import GeminiRealtimeConversationBackend
from jarvis_core.ai.realtime.voice_session import RealtimeVoiceSession
from jarvis_core.app import AppContext
from jarvis_state.conversation import ConversationState


class ScriptedVoiceBackend:
    kind = "fake_realtime"

    def __init__(self) -> None:
        self.audio_in: list[tuple[bytes, int]] = []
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
            RealtimeConversationEvent(type=RealtimeEventType.SESSION_STARTED, session_id=session_id, payload={})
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
        _ = call_id, result

    async def interrupt(self) -> None:
        self.interrupt_calls += 1

    async def close_session(self) -> None:
        self.closed = True
        await self._q.put(None)


@pytest.fixture
def app_ctx(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_WINDOWS_MODE", "fake")
    monkeypatch.setenv("JARVIS_VISION_MODE", "fake")
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")
    monkeypatch.setenv("JARVIS_BROWSER_MODE", "fake")
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "test_multi_model_stage2c3_barge_in.py")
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


def _loud_pcm() -> bytes:
    # Near-full-scale s16le — above barge-in energy gate.
    return b"\xff\x7f" * 160


@pytest.mark.asyncio
async def test_barge_in_stops_playback_and_interrupts(app_ctx):
    rt = app_ctx.create_session()
    backend = ScriptedVoiceBackend()
    src = FakeRealtimePcmSource(hold_open=True)
    sink = FakeRealtimePcmPlaybackSink()
    session = RealtimeVoiceSession(
        backend=backend,
        source=src,
        sink=sink,
        dispatcher=getattr(rt.conversation, "_multi_model")["dispatcher"],
        conversation=rt.conversation,
        barge_in_min_energy=0.01,
        barge_in_hold_frames=1,
        send_min_energy=0.0,
        stale_drop_timeout_s=0.5,
    )
    await session.start()
    sid = rt.session_id
    backend.emit(
        RealtimeConversationEvent(
            type=RealtimeEventType.ASSISTANT_AUDIO_CHUNK,
            session_id=sid,
            payload={"pcm": b"\x11\x11" * 80, "sample_rate_hz": 24000},
        )
    )
    await asyncio.sleep(0.05)
    assert sink.pcm
    src.push(_loud_pcm(), 16000)
    await asyncio.sleep(0.1)
    assert backend.interrupt_calls >= 1
    assert sink.cleared_count >= 1
    assert sink.pcm == b""
    n_in = len(backend.audio_in)
    src.push(b"\x03\x00" * 16, 16000)
    await asyncio.sleep(0.05)
    assert len(backend.audio_in) > n_in
    await session.stop()


@pytest.mark.asyncio
async def test_quiet_pcm_is_not_sent_to_backend(app_ctx):
    rt = app_ctx.create_session()
    backend = ScriptedVoiceBackend()
    src = FakeRealtimePcmSource(hold_open=True)
    sink = FakeRealtimePcmPlaybackSink()
    session = RealtimeVoiceSession(
        backend=backend,
        source=src,
        sink=sink,
        dispatcher=getattr(rt.conversation, "_multi_model")["dispatcher"],
        conversation=rt.conversation,
    )
    await session.start()
    src.push(b"\x00\x00" * 160, 16000)
    await asyncio.sleep(0.05)
    assert backend.audio_in == []
    src.push(_loud_pcm(), 16000)
    await asyncio.sleep(0.05)
    assert backend.audio_in
    await session.stop()


@pytest.mark.asyncio
async def test_stale_chunk_during_interrupt_is_dropped(app_ctx):
    rt = app_ctx.create_session()
    backend = ScriptedVoiceBackend()
    src = FakeRealtimePcmSource(hold_open=True)
    sink = FakeRealtimePcmPlaybackSink()
    session = RealtimeVoiceSession(
        backend=backend,
        source=src,
        sink=sink,
        dispatcher=getattr(rt.conversation, "_multi_model")["dispatcher"],
        conversation=rt.conversation,
        stale_drop_timeout_s=1.0,
    )
    await session.start()
    sid = rt.session_id
    backend.emit(
        RealtimeConversationEvent(
            type=RealtimeEventType.ASSISTANT_AUDIO_CHUNK,
            session_id=sid,
            payload={"pcm": b"OLDOLD", "sample_rate_hz": 24000},
        )
    )
    await asyncio.sleep(0.05)
    await session.barge_in()
    backend.emit(
        RealtimeConversationEvent(
            type=RealtimeEventType.ASSISTANT_AUDIO_CHUNK,
            session_id=sid,
            payload={"pcm": b"STALE!", "sample_rate_hz": 24000},
        )
    )
    await asyncio.sleep(0.05)
    assert b"STALE!" not in sink.pcm
    session.dropping_stale = False
    backend.emit(
        RealtimeConversationEvent(
            type=RealtimeEventType.ASSISTANT_AUDIO_CHUNK,
            session_id=sid,
            payload={"pcm": b"NEWPCM", "sample_rate_hz": 24000},
        )
    )
    await asyncio.sleep(0.05)
    assert b"NEWPCM" in sink.pcm
    await session.stop()


@pytest.mark.asyncio
async def test_sleep_releases_devices_and_backend(app_ctx):
    rt = app_ctx.create_session()
    backend = ScriptedVoiceBackend()
    src = FakeRealtimePcmSource(hold_open=True)
    sink = FakeRealtimePcmPlaybackSink()
    session = RealtimeVoiceSession(
        backend=backend,
        source=src,
        sink=sink,
        dispatcher=getattr(rt.conversation, "_multi_model")["dispatcher"],
        conversation=rt.conversation,
    )
    await session.start()
    await session.stop(reason="sleep")
    assert src.released
    assert sink.released
    assert backend.closed
    assert not session.is_active
    assert rt.conversation.activity == ConversationState.DORMANT.value
    assert not session._tasks


@pytest.mark.asyncio
async def test_unexpected_provider_close_cleans_up(app_ctx):
    rt = app_ctx.create_session()
    backend = ScriptedVoiceBackend()
    src = FakeRealtimePcmSource(hold_open=True)
    sink = FakeRealtimePcmPlaybackSink()
    session = RealtimeVoiceSession(
        backend=backend,
        source=src,
        sink=sink,
        dispatcher=getattr(rt.conversation, "_multi_model")["dispatcher"],
        conversation=rt.conversation,
    )
    await session.start()
    backend.emit(
        RealtimeConversationEvent(
            type=RealtimeEventType.SESSION_CLOSED,
            session_id=rt.session_id,
            payload={},
        )
    )
    await asyncio.sleep(0.15)
    assert not session.is_active
    assert src.released
    assert sink.released


@pytest.mark.asyncio
async def test_ingest_provider_interrupted_emits_event():
    from types import SimpleNamespace

    live = SimpleNamespace(
        sent=[],
        closed=False,
        _out=asyncio.Queue(),
    )

    class Adapter:
        async def send_realtime_input(self, **kwargs):
            live.sent.append(kwargs)

        async def receive(self):
            while True:
                item = await live._out.get()
                if item is None:
                    break
                yield item

        async def close(self):
            live.closed = True
            await live._out.put(None)

    async def factory(**_kwargs):
        return Adapter()

    backend = GeminiRealtimeConversationBackend(live_session_factory=factory, enable_audio=True)
    await backend.start_session(session_id="ses_t", context=BoundedRealtimeContext(session_id="ses_t", included=["identity"]))
    await live._out.put(
        SimpleNamespace(
            data=None,
            text=None,
            tool_call=None,
            usage_metadata=None,
            server_content=SimpleNamespace(interrupted=True, turn_complete=False, generation_complete=False, model_turn=None),
        )
    )
    evs = []
    async for ev in backend.receive_events():
        evs.append(ev)
        if ev.type == RealtimeEventType.INTERRUPTED:
            break
    await backend.close_session()
    assert any(e.type == RealtimeEventType.INTERRUPTED for e in evs)
