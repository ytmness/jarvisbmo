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
    ("text", "expected", "challenge"),
    [
        ("confirmar", "accept", None),
        ("Sí, confirmar", "accept", None),
        ("confirma", "accept", None),
        ("sí", "accept", "confirmar"),
        ("vale", "accept", "confirmar"),
        ("ok", "accept", "confirmar"),
        ("dale", "accept", "confirmar"),
        ("sí", "ambiguous", "confirmo cerrar calculadora"),
        ("confirmo cerrar calculadora", "accept", "confirmo cerrar calculadora"),
        ("Confirmo App Close Safe", "accept", "confirmo cerrar calculadora"),
        ("confirmo cerrar", "accept", "confirmo cerrar calculadora"),
        ("cancelar", "reject", "confirmo cerrar calculadora"),
        ("no, cancelar", "reject", None),
        ("rechazar", "reject", None),
        ("no", "reject", None),
        ("tal vez", "ambiguous", None),
        ("confirmo diagnostics require_confirmation", "ambiguous", None),
    ],
)
def test_voice_confirmation_grammar(text: str, expected: str, challenge: str | None) -> None:
    assert VoiceConfirmationMatcher().classify(text, expected_challenge=challenge) == expected


def test_voice_sleep_matcher_conjugations_and_reposo() -> None:
    from jarvis_audio.voice_confirm import VoiceSleepMatcher

    sleep = VoiceSleepMatcher()
    assert sleep.is_sleep("puedes dormir")
    assert sleep.is_sleep("Jarvis duerma")
    assert sleep.is_sleep("que te duermas")
    assert sleep.is_sleep("entra en reposo")
    assert sleep.is_sleep("modo reposo")
    assert sleep.is_sleep("ve a dormir")
    assert sleep.is_sleep("a dormir")
    assert not sleep.is_sleep("abre la calculadora")
    assert not sleep.is_sleep("multiplica 25 por 30")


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


def _voice_pipeline(
    frames: list[np.ndarray],
    *,
    transcript_texts: list[str] | None = None,
    **kwargs,
) -> tuple[AudioPipeline, StateMachine, FakeSpeech]:
    bus = InMemoryEventBus()
    sm = StateMachine(session_id="ses_test", bus=bus)
    speech = FakeSpeech(duration_s=2.0)
    kwargs.setdefault("barge_in_grace_ms", 0)
    kwargs.setdefault("barge_in_min_energy", 0.0)
    pipe = AudioPipeline(
        session_id="ses_test",
        state_machine=sm,
        bus=bus,
        devices=FakeDeviceEnumerator(),
        capture=FakeCapture(frames),
        vad=EnergyVad(),
        transcriber=FakeTranscriber(texts=transcript_texts or ["hola jarvis"]),
        speech=speech,
        config=AudioCaptureConfig(vad=VadConfig(min_speech_ms=64, silence_to_end_ms=100), max_duration_ms=5000),
        **kwargs,
    )
    return pipe, sm, speech


def _turn_frames() -> list[np.ndarray]:
    frame = 512  # 32 ms at 16 kHz
    speech = (np.sin(np.linspace(0, 80, frame)) * 12000).astype(np.int16)
    silence = np.zeros(frame, dtype=np.int16)
    return [speech] * 25 + [silence] * 10


def test_vad_close_tolerates_natural_pauses() -> None:
    assert VadConfig().silence_to_end_ms == 1500


def test_agent_profile_speaks_full_answer_by_default() -> None:
    from jarvis_ai_contracts.models import AgentProfile
    from jarvis_core.ai.profiles import get_profile

    profile = AgentProfile(profile_id="p", display_name="P", purpose="x", workspace_relpath="tmp/p")
    assert profile.tts_max_chars == 0
    general = get_profile("general-assistant")
    assert general.instructions is not None
    assert "Eres Jarvis" in general.instructions
    assert "2 a 5 frases" in general.instructions
    assert get_profile("developer-assistant").instructions is None


@pytest.mark.asyncio
async def test_long_reply_is_spoken_without_truncation() -> None:
    long_reply = "Puedo ayudarte con muchas cosas. " * 120
    pipe, _, speech = _voice_pipeline(_turn_frames(), barge_in=False)

    async def ai_ask(prompt: str) -> dict:
        return {"status": "completed", "speak_text": long_reply, "execution_id": "exe_x"}

    pipe.ai_ask = ai_ask
    result = await pipe.push_to_talk()
    assert result["reply_chars"] > 2000
    assert speech.spoken and "Puedo ayudarte con muchas cosas" in speech.spoken[0]


@pytest.mark.asyncio
async def test_markdown_reply_is_spoken_as_plain_language() -> None:
    pipe, _, speech = _voice_pipeline(_turn_frames(), barge_in=False)

    async def ai_ask(prompt: str) -> dict:
        return {
            "status": "completed",
            "speak_text": "## Resumen\n| A | B |\n|---|---|\n| **uno** | dos |\nPuedo ayudarte.",
            "execution_id": "exe_x",
        }

    pipe.ai_ask = ai_ask
    result = await pipe.push_to_talk()
    spoken = speech.spoken[0]
    assert "|" not in spoken
    assert "*" not in spoken
    assert "#" not in spoken
    assert "Puedo ayudarte" in spoken
    assert result["reply_chars"] == len(spoken)


@pytest.mark.asyncio
async def test_explicit_cap_still_truncates() -> None:
    pipe, _, speech = _voice_pipeline(_turn_frames(), barge_in=False, tts_max_chars=100)

    async def ai_ask(prompt: str) -> dict:
        return {"status": "completed", "speak_text": "x" * 500, "execution_id": "exe_x"}

    pipe.ai_ask = ai_ask
    result = await pipe.push_to_talk()
    assert result["reply_chars"] <= 100
    assert len(speech.spoken[0]) <= 100


@pytest.mark.asyncio
async def test_missing_speak_text_falls_back_to_truncated_response() -> None:
    long_reply = ("Linea de detalle larga. " * 80).strip()
    pipe, _, speech = _voice_pipeline(_turn_frames(), barge_in=False)

    async def ai_ask(prompt: str) -> dict:
        return {
            "status": "completed",
            "speak_text": None,
            "response_text": long_reply,
            "truncated_for_tts": True,
            "execution_id": "exe_x",
        }

    pipe.ai_ask = ai_ask
    result = await pipe.push_to_talk()
    spoken = speech.spoken[0]
    assert "demasiado larga" not in spoken.lower()
    assert "Linea de detalle" in spoken
    assert result["reply_chars"] <= 420


@pytest.mark.asyncio
async def test_barge_in_keyword_cancels_tts() -> None:
    pipe, _, speech = _voice_pipeline(
        _turn_frames(),
        barge_in=True,
        transcript_texts=["hola jarvis", "detente"],
    )
    result = await pipe.push_to_talk()
    assert result["barge_in"] is True
    assert result["speech_status"] == "cancelled"
    assert speech.stopped is True


@pytest.mark.asyncio
async def test_barge_in_sleep_keyword_cancels_and_routes_sleep() -> None:
    pipe, _, speech = _voice_pipeline(
        _turn_frames(),
        barge_in=True,
        transcript_texts=["hola jarvis", "puedes dormir"],
    )
    result = await pipe.push_to_talk()
    assert result["barge_in"] is True
    assert result["barge_reason"] == "sleep_keyword"
    assert result["route"] == "sleep"
    assert result["speech_status"] == "cancelled"
    assert speech.stopped is True


@pytest.mark.asyncio
async def test_barge_in_ignores_non_stop_speech() -> None:
    pipe, _, speech = _voice_pipeline(
        _turn_frames(),
        barge_in=True,
        transcript_texts=["hola jarvis", "me parece bien"],
    )
    result = await pipe.push_to_talk()
    assert result["barge_in"] is False
    assert result["speech_status"] == "completed"


@pytest.mark.asyncio
async def test_barge_in_grace_skips_monitor() -> None:
    pipe, _, speech = _voice_pipeline(
        _turn_frames(),
        barge_in=True,
        barge_in_grace_ms=5000,
        transcript_texts=["hola jarvis", "detente"],
    )
    result = await pipe.push_to_talk()
    assert result["barge_in"] is False
    assert result["speech_status"] == "completed"
    assert speech.stopped is False


@pytest.mark.asyncio
async def test_barge_in_disabled_lets_tts_finish() -> None:
    pipe, _, speech = _voice_pipeline(_turn_frames(), barge_in=False)
    result = await pipe.push_to_talk()
    assert result["barge_in"] is False
    assert result["speech_status"] == "completed"


@pytest.mark.asyncio
async def test_voice_debug_text_is_opt_in(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JARVIS_VOICE_DEBUG", raising=False)
    pipe, _, _ = _voice_pipeline(_turn_frames(), barge_in=False)
    assert "debug" not in await pipe.push_to_talk()

    monkeypatch.setenv("JARVIS_VOICE_DEBUG", "1")
    pipe, _, _ = _voice_pipeline(_turn_frames(), barge_in=False)
    debug = (await pipe.push_to_talk())["debug"]
    assert debug["transcript"] == "hola jarvis"
    assert debug["reply"]


@pytest.mark.asyncio
async def test_voice_debug_text_never_reaches_events(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JARVIS_VOICE_DEBUG", "1")
    pipe, _, _ = _voice_pipeline(_turn_frames(), barge_in=False)
    seen: list[str] = []
    pipe.bus.subscribe(None, lambda event: seen.append(event.model_dump_json()))
    await pipe.push_to_talk()
    assert seen
    assert not any("hola jarvis" in payload for payload in seen)
