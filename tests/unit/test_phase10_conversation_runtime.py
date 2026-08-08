"""Phase 10 unit coverage — conversation SM, model router, context, registry, timeout."""

from __future__ import annotations

import asyncio

import pytest

from jarvis_ai_contracts.persona import JarvisPersona
from jarvis_audio.conversation import ConversationSession
from jarvis_audio.wakeword import CommercialLocalWakeWordBackend, FakeWakeWordBackend, LocalWakeWordBackend
from jarvis_audio_contracts.noise_profile import NoiseProfile
from jarvis_audio_contracts.response_style import ResponseStyleClass, ResponseStylePolicy
from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_core.ai.ai_request_context import AiRequestContextBuilder
from jarvis_core.ai.intent_router import IntentCategory, IntentDecision, IntentRouter
from jarvis_core.ai.model_router import ModelRouter
from jarvis_core.app import AppContext
from jarvis_core.diagnostics.capability_registry import build_capability_registry
from jarvis_state.conversation import ConversationState, ConversationStateMachine
from jarvis_state.machine import StateMachine
from jarvis_events.bus import InMemoryEventBus
import numpy as np


def test_conversation_state_machine_dormant_wake_followup() -> None:
    sm = ConversationStateMachine(session_id="ses_test")
    assert sm.state == ConversationState.DORMANT
    sm.transition(ConversationState.AWAKE, reason="wake")
    sm.transition(ConversationState.LISTENING, reason="ptt")
    sm.transition(ConversationState.TRANSCRIBING, reason="stt")
    sm.transition(ConversationState.ROUTING, reason="router")
    sm.transition(ConversationState.EXECUTING, reason="fast")
    sm.transition(ConversationState.SPEAKING, reason="tts")
    sm.transition(ConversationState.WAITING_FOLLOWUP, reason="await")
    sm.transition(ConversationState.SLEEPING, reason="sleep")
    sm.transition(ConversationState.DORMANT, reason="done")
    assert sm.state == ConversationState.DORMANT


def test_commercial_local_alias() -> None:
    assert CommercialLocalWakeWordBackend is LocalWakeWordBackend


def test_model_router_profiles() -> None:
    ctx = AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))
    assert ctx.ai is not None
    router = ModelRouter(ctx.ai.catalog)
    assert router.profile_for(IntentDecision(intent=IntentCategory.CONVERSATION, confidence=0.5, route="cursor")) == "conversation-fast"
    assert router.profile_for(IntentDecision(intent=IntentCategory.WEB, confidence=0.8, route="cursor")) == "web-researcher"
    assert router.profile_for(IntentDecision(intent=IntentCategory.VISION, confidence=0.8, route="cursor")) == "visual-observer"
    assert router.profile_for(IntentDecision(intent=IntentCategory.DEVELOPER, confidence=0.8, route="cursor")) == "developer-assistant"


def test_capability_registry_warns_on_fake() -> None:
    ctx = AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))
    caps = build_capability_registry(ctx)
    assert caps.warning_code() == "INTERACTIVE_RUNTIME_HAS_FAKE_BACKENDS"
    assert "app.open" in caps.implemented_ids()
    file_search = caps.get("file.search")
    assert file_search is not None
    assert file_search.implementation.value == "DEFERRED"


def test_response_style_error_class() -> None:
    p = ResponseStylePolicy()
    assert p.choose_class(style_class="error") == ResponseStyleClass.ERROR
    assert "accionable" in p.prompt_hint(ResponseStyleClass.ERROR).lower() or "causa" in p.prompt_hint(ResponseStyleClass.ERROR).lower()


def test_persona_instructions_no_user_pii() -> None:
    persona = JarvisPersona()
    block = persona.to_instructions_block()
    assert "Jarvis" in block
    assert "personality_version" not in block.lower() or "versión" in block.lower()
    assert persona.assistant_name == "Jarvis"


def test_noise_profile_adaptive() -> None:
    profile = NoiseProfile()
    frame = (np.random.randn(320) * 0.01).astype(np.float32)
    profile.observe(frame)
    assert profile.sample_count == 1
    assert profile.adaptive_min_energy(0.02) >= 0.02


@pytest.mark.asyncio
async def test_followup_timeout_enters_dormant() -> None:
    bus = InMemoryEventBus()
    sm = StateMachine(session_id="ses_idle", bus=bus)
    wake = FakeWakeWordBackend()
    await wake.start()

    class _Audio:
        keep_conversation_active = True

        async def push_to_talk(self):
            return {"status": "noop"}

    session = ConversationSession(
        session_id="ses_idle",
        state_machine=sm,
        audio=_Audio(),
        wake=wake,
        followup_timeout_seconds=0,
        idle_sleep_seconds=999,
    )
    session.conversation_sm.force(ConversationState.WAITING_FOLLOWUP, reason="test")
    session.last_activity_monotonic -= 1
    out = await session.run_turn()
    assert out.get("status") == "followup_timeout"
    assert session.activity == "DORMANT"


@pytest.mark.asyncio
async def test_ai_context_builder_includes_persona_only_for_short_chat() -> None:
    builder = AiRequestContextBuilder(persona=JarvisPersona())
    decision = IntentDecision(intent=IntentCategory.CONVERSATION, confidence=0.4, route="cursor", needs_ai=True)
    assembled = await builder.build(prompt="hola", decision=decision, session_id="ses")
    assert "persona" in assembled.included
    assert assembled.memory_pack is None


def test_intent_router_interrupt_and_volume() -> None:
    r = IntentRouter()
    assert r.route("detente").route == "stop"
    vol = r.route("pon el volumen al 30")
    assert vol.route == "fast_path"
    assert vol.tool_id == "audio.volume.set"
    assert vol.arguments.get("level") == 30


def test_create_session_wires_model_router_path() -> None:
    ctx = AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))
    runtime = ctx.create_session()
    assert runtime.conversation is not None
    assert runtime.conversation.followup_timeout_seconds >= 1
    assert runtime.audio.intent_handler is not None
    assert runtime.audio.ai_ask is not None
