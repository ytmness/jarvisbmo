"""Stage 2C.1 — product PCM source/sink; no Gemini coupling, no hardware in CI."""

from __future__ import annotations

import asyncio
import time

import pytest

from jarvis_ai_contracts.realtime import RealtimeConversationEvent, RealtimeEventType
from jarvis_audio.fakes import FakeRealtimePcmPlaybackSink, FakeRealtimePcmSource
from jarvis_audio.pcm import resample_pcm_s16le
from jarvis_core.ai.realtime.audio_bridge import InMemoryPcmSink
from jarvis_core.ai.realtime.gemini_live import GEMINI_LIVE_INPUT_RATE_HZ, resample_pcm_s16le as gemini_resample


class RecordingBackend:
    kind = "fake_realtime"

    def __init__(self) -> None:
        self.audio_in: list[tuple[bytes, int]] = []
        self._out: asyncio.Queue[RealtimeConversationEvent | None] = asyncio.Queue()
        self.interrupted = False
        self.closed = False

    async def send_audio_chunk(self, pcm: bytes, *, sample_rate_hz: int) -> None:
        self.audio_in.append((bytes(pcm), int(sample_rate_hz)))

    def emit(self, ev: RealtimeConversationEvent) -> None:
        self._out.put_nowait(ev)

    def receive_events(self):
        return self._iter()

    async def _iter(self):
        while True:
            item = await self._out.get()
            if item is None:
                break
            yield item

    async def interrupt(self) -> None:
        self.interrupted = True

    async def close_session(self) -> None:
        self.closed = True
        await self._out.put(None)


@pytest.mark.asyncio
async def test_source_chunks_reach_backend_in_order():
    src = FakeRealtimePcmSource(
        pending=[(b"\x01\x00", 16000), (b"\x02\x00", 16000)],
        hold_open=False,
    )
    backend = RecordingBackend()
    await src.start()
    async for pcm, rate in src.chunks():
        await backend.send_audio_chunk(pcm, sample_rate_hz=rate)
    await src.release()
    assert backend.audio_in == [(b"\x01\x00", 16000), (b"\x02\x00", 16000)]
    assert src.released


@pytest.mark.asyncio
async def test_assistant_chunks_play_before_turn_complete():
    sink = FakeRealtimePcmPlaybackSink()
    backend = RecordingBackend()
    sid = "ses_t"
    backend.emit(
        RealtimeConversationEvent(
            type=RealtimeEventType.ASSISTANT_AUDIO_CHUNK,
            session_id=sid,
            payload={"pcm": b"\x11\x22" * 8, "sample_rate_hz": 24000},
        )
    )
    backend.emit(
        RealtimeConversationEvent(
            type=RealtimeEventType.ASSISTANT_AUDIO_CHUNK,
            session_id=sid,
            payload={"pcm": b"\x33\x44" * 8, "sample_rate_hz": 24000},
        )
    )
    backend.emit(
        RealtimeConversationEvent(type=RealtimeEventType.TURN_COMPLETE, session_id=sid, payload={})
    )
    await backend.close_session()

    turn_at = None
    async for ev in backend.receive_events():
        if ev.type == RealtimeEventType.ASSISTANT_AUDIO_CHUNK:
            await sink.write(ev.payload["pcm"], sample_rate_hz=int(ev.payload["sample_rate_hz"]))
        elif ev.type == RealtimeEventType.TURN_COMPLETE:
            turn_at = time.monotonic()
    assert sink.first_write_monotonic is not None
    assert turn_at is not None
    assert sink.first_write_monotonic <= turn_at
    assert len(sink.chunks) == 2
    assert sink.pcm.startswith(b"\x11\x22")


@pytest.mark.asyncio
async def test_interrupt_clears_playback_buffer():
    sink = FakeRealtimePcmPlaybackSink()
    await sink.write(b"\x01\x00" * 40, sample_rate_hz=24000)
    assert sink.pcm
    await sink.clear()
    await sink.stop()
    assert sink.pcm == b""
    await sink.write(b"\x02\x00" * 4, sample_rate_hz=24000)
    assert sink.pcm == b"\x02\x00" * 4


@pytest.mark.asyncio
async def test_close_releases_source_and_sink():
    src = FakeRealtimePcmSource(pending=[], hold_open=True)
    sink = FakeRealtimePcmPlaybackSink()
    await src.start()
    await sink.write(b"\x00\x00", sample_rate_hz=24000)
    await src.release()
    await sink.release()
    assert src.released
    assert sink.released


def test_inmemory_sink_clear_allows_writes_again():
    async def _run():
        sink = InMemoryPcmSink()
        await sink.write(b"aa", sample_rate_hz=24000)
        await sink.stop()
        await sink.clear()
        await sink.write(b"bb", sample_rate_hz=24000)
        assert sink.pcm == b"bb"

    asyncio.run(_run())


def test_resample_shared_with_gemini_module():
    pcm = b"\x00\x01" * 10
    assert resample_pcm_s16le(pcm, GEMINI_LIVE_INPUT_RATE_HZ, GEMINI_LIVE_INPUT_RATE_HZ) == pcm
    assert gemini_resample is resample_pcm_s16le


@pytest.mark.hardware
@pytest.mark.asyncio
async def test_hardware_open_close_optional():
    from jarvis_audio.realtime_io import CaptureRealtimePcmSource, SoundDevicePcmPlaybackSink

    try:
        from jarvis_audio.devices.sounddevice_devices import SoundDeviceCapture, SoundDeviceEnumerator
    except Exception:
        pytest.skip("sounddevice unavailable")
    enum = SoundDeviceEnumerator()
    devices = enum.list_devices()
    mic = next((d for d in devices if d.max_input_channels > 0), None)
    spk = next((d for d in devices if d.max_output_channels > 0), None)
    if mic is None or spk is None:
        pytest.skip("no audio devices")
    src = CaptureRealtimePcmSource(capture=SoundDeviceCapture(), device=mic)
    sink = SoundDevicePcmPlaybackSink(device=spk)
    await src.start()
    await sink.write(b"\x00\x00" * 240, sample_rate_hz=24000)
    await src.release()
    await sink.release()
    assert src.released
    assert sink.released
