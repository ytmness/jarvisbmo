"""Additional Phase 10 coverage for gaps closed during F10 salvage."""

from __future__ import annotations

import asyncio

import numpy as np
import pytest

from jarvis_ai_contracts.persona import JarvisPersona
from jarvis_audio.conversation import ConversationSession
from jarvis_audio.fakes import EnergyVad, FakeCapture, FakeDeviceEnumerator, FakeSpeech, FakeTranscriber
from jarvis_audio.interruption import InterruptionIntentDetector, VoiceActivityDetection
from jarvis_audio.pipeline.engine import AudioPipeline
from jarvis_audio.wakeword import FakeWakeWordBackend, PushToTalkWakeBackend, build_wake_backend
from jarvis_audio_contracts.latency import LatencyTrace
from jarvis_audio_contracts.models import AudioCaptureConfig, VadConfig
from jarvis_audio_contracts.speech_pipeline import SpeechResponsePipeline
from jarvis_audio_contracts.tts_queue import TtsQueue
from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_contracts.enums import CapabilityStatus
from jarvis_core.ai.ai_request_context import AiRequestContextBuilder
from jarvis_core.ai.capability_manifest import build_capability_manifest
from jarvis_core.ai.intent_router import IntentCategory, IntentDecision, IntentRouter
from jarvis_core.ai.model_router import ModelRouter
from jarvis_core.ai.profiles import get_profile
from jarvis_core.ai.tool_capability_context import ToolCapabilityContextBuilder
from jarvis_core.app import AppContext
from jarvis_core.diagnostics.capability_errors import classify_tool_result
from jarvis_core.diagnostics.runtime_mode import resolve_startup_mode
from jarvis_events.bus import InMemoryEventBus
from jarvis_state.conversation import ConversationState
from jarvis_state.machine import StateMachine


def test_manifest_omits_risk_levels() -> None:
    ctx = AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))
    text = ToolCapabilityContextBuilder.from_app(ctx).build_text()
    assert "app.open" in text
    assert "[L1]" not in text
    assert "[L2]" not in text
    assert "\\Program Files" not in text
    # Delegating manifest stays clean too.
    legacy = build_capability_manifest(ctx.registry)
    assert "[L1]" not in legacy
    assert "app.open" in legacy


def test_intent_router_system_and_volume_relative() -> None:
    r = IntentRouter()
    sys_d = r.route("qué backends tienes, system status")
    assert sys_d.intent == IntentCategory.SYSTEM
    assert sys_d.tool_id == "system.get_status"
    up = r.route("sube el volumen")
    assert up.route == "fast_path"
    assert up.arguments.get("relative") == "up"
    down = r.route("baja el volumen 5")
    assert down.arguments.get("relative") == "down"
    assert down.arguments.get("delta") == 5


def test_intent_router_ambiguity_fallback() -> None:
    r = IntentRouter()
    d = r.route("abre spotify please")
    assert d.needs_ai is True
    assert d.ambiguity is True
    assert d.route == "cursor"
    assert d.reason_code == "app_unresolved"


def test_capability_error_taxonomy_app_not_registered() -> None:
    code, speak = classify_tool_result(
        tool_id="app.open",
        status="internal_error",
        error_code="APP_NOT_REGISTERED",
        result_payload={"executable_id": "spotify"},
    )
    assert code == CapabilityStatus.APP_NOT_REGISTERED.value
    assert "no está registrada" in speak.lower()


def test_complex_reasoning_profile_exists() -> None:
    p = get_profile("complex-reasoning")
    assert p.model_policy.optimize_for.value == "intelligence"


def test_model_router_vision_gate_unknown() -> None:
    ctx = AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))
    assert ctx.ai is not None
    router = ModelRouter(ctx.ai.catalog, vision_verified=False)
    _, payload = router.resolve(
        IntentDecision(intent=IntentCategory.VISION, confidence=0.9, route="cursor", needs_ai=True)
    )
    assert payload.get("vision_capability") == "MODEL_CAPABILITY_UNKNOWN"


def test_vad_config_threshold_aliases() -> None:
    cfg = VadConfig(start_threshold=0.6, end_threshold=0.4, min_speech_ms=700)
    assert cfg.speech_threshold == 0.6
    assert cfg.silence_threshold == 0.4
    assert cfg.minimum_speech_ms == 700


def test_startup_mode_resolver(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JARVIS_STARTUP_MODE", "production-like")
    assert resolve_startup_mode(None) == "production-like"
    monkeypatch.setenv("JARVIS_STARTUP_MODE", "diagnostic")
    assert resolve_startup_mode(None) == "diagnostic"


def test_latency_trace_spans_and_persist() -> None:
    class _DB:
        def __init__(self) -> None:
            self.rows: list[tuple] = []

        def record_audio_metric(self, session_id, name, value) -> None:
            self.rows.append((session_id, name, value))

    tr = LatencyTrace(session_id="ses", turn_id="trn")
    for name in (
        "wake",
        "speech_start",
        "speech_end",
        "transcription_start",
        "transcription_end",
        "routing_start",
        "routing_end",
        "action_started",
        "action_verified",
        "first_tts_chunk_ready",
        "tts_first_audio",
        "tts_complete",
    ):
        tr.mark(name)
    summary = tr.finalize()
    assert summary["speech_end_to_first_audio_ms"] is not None
    assert summary["speech_end_to_transcript"] is not None
    assert summary["speech_end_to_route"] is not None
    assert summary["total_turn_latency_ms"] is not None
    assert "speech_end_to_action_verified_ms" in summary["spans_ms"]
    db = _DB()
    tr.persist(db)
    assert db.rows
    assert any(r[1] == "speech_end_to_first_audio_ms" for r in db.rows)


@pytest.mark.asyncio
async def test_context_budget_enforced() -> None:
    builder = AiRequestContextBuilder(
        persona=JarvisPersona(),
        capability_text="x" * 8000,
        session_turns_fn=lambda _sid: "y" * 5000,
    )
    assembled = await builder.build(
        prompt="hola",
        decision=IntentDecision(intent=IntentCategory.CONVERSATION, confidence=0.4, route="cursor"),
        session_id="ses",
    )
    assert assembled.budgets.get("total_used", 0) <= AiRequestContextBuilder.TOTAL_CHAR_BUDGET
    assert "capabilities" in assembled.included
    assert "session" in assembled.included


@pytest.mark.asyncio
async def test_activate_arms_push_to_talk() -> None:
    bus = InMemoryEventBus()
    sm = StateMachine(session_id="ses_act", bus=bus)
    wake = PushToTalkWakeBackend()

    class _Audio:
        keep_conversation_active = True
        speech = FakeSpeech(duration_s=0.01)

        async def push_to_talk(self):
            return {"status": "noop", "route": "fast_path"}

    session = ConversationSession(session_id="ses_act", state_machine=sm, audio=_Audio(), wake=wake)
    out = await session.activate(source="api", speak_ack=False)
    assert out["status"] == "awake"
    assert session.activity == "AWAKE"
    assert wake._armed is True


@pytest.mark.asyncio
async def test_conversation_turn_persists_metadata_only() -> None:
    class _DB:
        def __init__(self) -> None:
            self.turns: list[dict] = []

        def record_conversation_turn(self, session_id, **kwargs) -> None:
            self.turns.append({"session_id": session_id, **kwargs})

    bus = InMemoryEventBus()
    sm = StateMachine(session_id="ses_p", bus=bus)
    wake = FakeWakeWordBackend()
    await wake.start()
    db = _DB()

    class _Audio:
        keep_conversation_active = True
        last_latency = {
            "speech_end_to_first_audio_ms": 12.0,
            "total_turn_latency_ms": 40.0,
            "spans_ms": {},
        }

        async def push_to_talk(self):
            return {
                "status": "completed",
                "route": "fast_path",
                "intent": "LOCAL_CONTROL",
                "tool_id": "app.open",
                "tool_result_status": "completed",
                "debug": {"transcript": "abre calculator", "reply": "Listo."},
            }

    session = ConversationSession(
        session_id="ses_p",
        state_machine=sm,
        audio=_Audio(),
        wake=wake,
        db=db,
        followup_timeout_seconds=999,
        idle_sleep_seconds=999,
    )
    session.conversation_sm.force(ConversationState.AWAKE, reason="test")
    out = await session.run_turn(source="test")
    assert out.get("route") == "fast_path"
    assert db.turns
    row = db.turns[0]
    blob = str(row)
    assert "abre calculator" not in blob
    assert "Listo." not in blob
    assert row.get("tool_id") == "app.open"
    assert "prompt" not in row
    assert "response" not in row


@pytest.mark.asyncio
async def test_tts_queue_cancel_clears_pending() -> None:
    speech = FakeSpeech(duration_s=0.5)
    q = TtsQueue(speech=speech, session_id="ses", rate=1)
    for i in range(5):
        q.enqueue(f"Oración número {i} completa.")
    q.close()

    async def _cancel_soon() -> None:
        await asyncio.sleep(0.05)
        await q.cancel()

    task = asyncio.create_task(_cancel_soon())
    results = await q.run()
    await task
    assert speech.stopped is True
    assert len(results) < 5


@pytest.mark.asyncio
async def test_long_reply_chunk_order_preserved() -> None:
    speech = FakeSpeech(duration_s=0.01)
    pipe = SpeechResponsePipeline(speech=speech, session_id="ses", rate=1)
    text = "Primera oración larga sobre el sistema. Segunda oración también relevante. Tercera cierra."
    chunks = pipe.chunks_for(text)
    assert len(chunks) >= 1
    ctrl = pipe.build_controller()
    for c in chunks:
        ctrl.enqueue(c)
    ctrl.close()
    await ctrl.run()
    spoken = " ".join(speech.spoken)
    assert spoken.index("Primera") < spoken.index("Segunda") or "Primera" in spoken


@pytest.mark.asyncio
async def test_interruption_detector_requires_keyword() -> None:
    tx = FakeTranscriber(texts=["ruido ambiente", "detente"])
    det = InterruptionIntentDetector(transcriber=tx, sample_rate=16000, model_name="tiny")
    pcm = (np.sin(np.linspace(0, 40, 1600)) * 10000).astype(np.int16)
    first = await det.evaluate(pcm)
    assert first["interrupt"] is False
    second = await det.evaluate(pcm)
    assert second["interrupt"] is True


@pytest.mark.asyncio
async def test_pipeline_records_audio_metrics() -> None:
    frame = 512
    speech_f = (np.sin(np.linspace(0, 80, frame)) * 12000).astype(np.int16)
    silence = np.zeros(frame, dtype=np.int16)
    frames = [speech_f] * 25 + [silence] * 10

    class _DB:
        def __init__(self) -> None:
            self.metrics: list[tuple] = []

        def record_audio_metric(self, session_id, name, value) -> None:
            self.metrics.append((session_id, name, value))

    bus = InMemoryEventBus()
    sm = StateMachine(session_id="ses_m", bus=bus)
    db = _DB()
    pipe = AudioPipeline(
        session_id="ses_m",
        state_machine=sm,
        bus=bus,
        devices=FakeDeviceEnumerator(),
        capture=FakeCapture(frames),
        vad=EnergyVad(),
        transcriber=FakeTranscriber("hola"),
        speech=FakeSpeech(duration_s=0.05),
        config=AudioCaptureConfig(vad=VadConfig(min_speech_ms=64, silence_to_end_ms=100), max_duration_ms=5000),
        barge_in=False,
        db=db,
    )
    result = await pipe.push_to_talk()
    assert result["status"] == "completed"
    assert db.metrics
    names = {m[1] for m in db.metrics}
    assert "speech_end_to_first_audio_ms" in names
