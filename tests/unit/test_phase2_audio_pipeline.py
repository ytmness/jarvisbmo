from __future__ import annotations

import numpy as np
import pytest

from jarvis_audio.capture.ring_buffer import RingBuffer
from jarvis_audio.fakes import EnergyVad, FakeCapture, FakeDeviceEnumerator, FakeSpeech, FakeTranscriber
from jarvis_audio.pipeline.engine import AudioPipeline
from jarvis_audio.voice_confirm import VoiceConfirmationMatcher
from jarvis_audio_contracts.models import AudioCaptureConfig, VadConfig
from jarvis_contracts.enums import AssistantState
from jarvis_events.bus import InMemoryEventBus
from jarvis_state.machine import StateMachine


def test_ring_buffer_overflow_drops_oldest() -> None:
    buf = RingBuffer(3)
    assert buf.push(np.array([1], dtype=np.int16))
    assert buf.push(np.array([2], dtype=np.int16))
    assert buf.push(np.array([3], dtype=np.int16))
    ok = buf.push(np.array([4], dtype=np.int16))
    assert ok is False
    assert buf.overflows == 1
    assert len(buf) == 3
    first = buf.pop()
    assert first is not None
    assert int(first[0]) == 2


def test_energy_vad_segments_synthetic_speech() -> None:
    vad = EnergyVad()
    cfg = VadConfig(min_speech_ms=64, silence_to_end_ms=100)
    sr = 16000
    frame = 512
    silence = np.zeros(frame, dtype=np.int16)
    speech = (np.sin(np.linspace(0, 40, frame)) * 10000).astype(np.int16)
    events = []
    for _ in range(5):
        events.append(vad.process_frame(speech, sr, cfg)["event"])
    for _ in range(8):
        events.append(vad.process_frame(silence, sr, cfg)["event"])
    assert "speech_started" in events
    assert "speech_ended" in events


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("confirmar", "accept"),
        ("Sí, confirmar", "accept"),
        ("confirma", "accept"),
        ("cancelar", "reject"),
        ("no, cancelar", "reject"),
        ("rechazar", "reject"),
        ("tal vez", "ambiguous"),
        ("confirmo diagnostics require_confirmation", "ambiguous"),
    ],
)
def test_voice_confirmation_grammar(text: str, expected: str) -> None:
    assert VoiceConfirmationMatcher().classify(text) == expected


@pytest.mark.asyncio
async def test_pipeline_ptt_with_fakes() -> None:
    sr = 16000
    frame = 512
    speech = (np.sin(np.linspace(0, 80, frame)) * 12000).astype(np.int16)
    silence = np.zeros(frame, dtype=np.int16)
    frames = [speech] * 8 + [silence] * 10
    bus = InMemoryEventBus()
    sm = StateMachine(session_id="ses_test", bus=bus)
    pipe = AudioPipeline(
        session_id="ses_test",
        state_machine=sm,
        bus=bus,
        devices=FakeDeviceEnumerator(),
        capture=FakeCapture(frames),
        vad=EnergyVad(),
        transcriber=FakeTranscriber("hola jarvis"),
        speech=FakeSpeech(),
        config=AudioCaptureConfig(vad=VadConfig(min_speech_ms=64, silence_to_end_ms=100), max_duration_ms=5000),
    )
    result = await pipe.push_to_talk()
    assert result["status"] == "completed"
    assert sm.state == AssistantState.IDLE
    assert result["transcript_chars"] > 0
