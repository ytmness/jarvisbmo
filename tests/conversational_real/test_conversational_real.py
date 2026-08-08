"""conversational_real — integrated fast path with real Windows when available."""

from __future__ import annotations

import os

import numpy as np
import pytest

from jarvis_audio.fakes import EnergyVad, FakeCapture, FakeTranscriber
from jarvis_audio_contracts.models import AudioCaptureConfig, VadConfig
from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_contracts.enums import ToolResultStatus
from jarvis_core.app import AppContext


pytestmark = pytest.mark.conversational_real


@pytest.fixture()
def ctx(monkeypatch: pytest.MonkeyPatch) -> AppContext:
    monkeypatch.setenv("JARVIS_AUDIO_MODE", os.environ.get("JARVIS_AUDIO_MODE", "fake"))
    monkeypatch.setenv("JARVIS_WINDOWS_MODE", os.environ.get("JARVIS_WINDOWS_MODE", "real"))
    monkeypatch.setenv("JARVIS_CURSOR_MODE", "simulated")
    monkeypatch.setenv("JARVIS_BROWSER_MODE", "fake")
    monkeypatch.setenv("JARVIS_GRAPH_MODE", "fake")
    monkeypatch.setenv("JARVIS_WAKE_MODE", "push_to_talk")
    return AppContext.create(config=JarvisRuntimeConfig(environment=Environment.DEVELOPMENT))


def _speech_frames() -> list[np.ndarray]:
    frame = 512
    speech = (np.sin(np.linspace(0, 80, frame)) * 12000).astype(np.int16)
    silence = np.zeros(frame, dtype=np.int16)
    return [speech] * 25 + [silence] * 10


@pytest.mark.asyncio
async def test_conversational_fast_path_windows(ctx: AppContext) -> None:
    """Text turns → IntentRouter → Policy/Broker → real Windows."""
    runtime = ctx.create_session()
    assert runtime.conversation is not None
    assert runtime.conversation.activity == "DORMANT"
    woke = await runtime.conversation.activate(source="test", speak_ack=False)
    assert woke.get("status") == "awake"
    assert runtime.conversation.activity == "AWAKE"

    handler = runtime.audio.intent_handler
    assert handler is not None

    opened = await handler("Abre Calculator")
    assert opened is not None
    assert opened.get("route") == "fast_path"
    assert opened.get("tool_id") == "app.open"
    assert opened.get("tool_result_status") in {
        ToolResultStatus.COMPLETED.value,
        ToolResultStatus.PARTIAL.value,
        "completed",
        "partial",
    }

    vol = await handler("Pon el volumen al 30")
    assert vol is not None
    assert vol.get("route") == "fast_path"
    assert vol.get("tool_id") == "audio.volume.set"

    active = await handler("Qué ventana tengo activa")
    assert active is not None
    assert active.get("route") == "fast_path"
    assert active.get("tool_id") == "window.active"
    assert "ventana" in (active.get("speak_text") or "").lower() or active.get("tool_result_status") in {
        "completed",
        "partial",
    }

    sleep = await handler("Gracias Jarvis, puedes dormir")
    assert sleep is not None
    assert sleep.get("route") == "sleep"
    await runtime.conversation.enter_dormant()
    assert runtime.conversation.activity == "DORMANT"


@pytest.mark.asyncio
async def test_conversational_push_to_talk_fast_path(ctx: AppContext) -> None:
    """Full push_to_talk path with fixture PCM → STT fixture → IntentRouter → Windows."""
    runtime = ctx.create_session()
    assert runtime.audio is not None
    # Inject deterministic capture / STT while keeping real Windows tools + SAPI if present.
    runtime.audio.capture = FakeCapture(_speech_frames())
    runtime.audio.vad = EnergyVad()
    runtime.audio.transcriber = FakeTranscriber("Abre Calculator")
    runtime.audio.config = AudioCaptureConfig(
        vad=VadConfig(min_speech_ms=64, silence_to_end_ms=100),
        max_duration_ms=5000,
    )
    runtime.audio.barge_in = False

    woke = await runtime.conversation.activate(source="ptt", speak_ack=False)
    assert woke.get("status") == "awake"

    turn = await runtime.audio.push_to_talk()
    assert turn.get("route") == "fast_path"
    assert turn.get("status") == "completed"
    latency = turn.get("latency") or runtime.audio.last_latency or {}
    # Fast-path marks action_* when intent_handler runs with current_trace.
    spans = latency.get("spans_ms") or {}
    assert latency.get("speech_end_to_first_audio_ms") is not None or "speech_end_to_first_audio_ms" in spans
    # Prefer verified action span when tool executed.
    assert (
        "speech_end_to_action_verified_ms" in spans
        or turn.get("tool_id") == "app.open"
        or (turn.get("ai") or {}).get("status")
    )
