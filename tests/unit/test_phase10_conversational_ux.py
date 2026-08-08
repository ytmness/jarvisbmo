from __future__ import annotations

import pytest

from jarvis_audio.wakeword import (
    PROHIBITED_MODEL_IDS,
    LocalWakeWordBackend,
    PushToTalkWakeBackend,
    WakeWordModelManifest,
    build_wake_backend,
)
from jarvis_core.ai.capability_manifest import build_capability_manifest
from jarvis_core.ai.intent_router import IntentRouter
from jarvis_core.ai.profiles import CONVERSATION_FAST, GENERAL, get_profile
from jarvis_core.diagnostics.capability_matrix import DEFERRED_CATALOG_TOOLS, build_capability_matrix
from jarvis_contracts.enums import AssistantState, CapabilityStatus
from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_core.app import AppContext
from jarvis_audio_contracts.speech_formatter import SpeechFormatter
from jarvis_audio_contracts.response_style import ResponseStyle, ResponseStylePolicy
from jarvis_audio.voice_confirm import VoiceSleepMatcher
from jarvis_state.machine import ALLOWED


def test_general_instructions_do_not_deny_windows() -> None:
    text = (GENERAL.instructions or "").lower()
    assert "no puedes controlar la ui" not in text
    assert "jarvis.propose_tool" in (GENERAL.instructions or "")
    assert "herramientas disponibles" in text


def test_capability_manifest_lists_registered_tools() -> None:
    ctx = AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))
    block = build_capability_manifest(ctx.registry, profile_id="general-assistant")
    assert "app.open" in block
    assert "window.active" in block
    assert "audio.volume.set" in block
    assert "obsidian.search" in block


def test_conversation_fast_profile_exists() -> None:
    p = get_profile("conversation-fast")
    assert p.profile_id == CONVERSATION_FAST.profile_id
    assert p.model_policy.optimize_for.value == "speed"


def test_intent_router_fast_path_open_calculator() -> None:
    r = IntentRouter().route("Abre Calculator")
    assert r.route == "fast_path"
    assert r.tool_id == "app.open"
    assert r.arguments == {"executable_id": "calculator"}


def test_intent_router_sleep() -> None:
    r = IntentRouter().route("Gracias Jarvis, puedes dormir")
    assert r.route == "sleep"


def test_voice_sleep_matcher() -> None:
    assert VoiceSleepMatcher().is_sleep("Eso es todo, descansa")


def test_states_include_dormant_awake_conversation() -> None:
    assert AssistantState.DORMANT in ALLOWED
    assert AssistantState.AWAKE in ALLOWED[AssistantState.DORMANT]
    assert AssistantState.CONVERSATION_ACTIVE in ALLOWED[AssistantState.AWAKE]
    assert AssistantState.DORMANT in ALLOWED[AssistantState.SPEAKING]


def test_wake_backend_default_is_ptt() -> None:
    b = build_wake_backend("push_to_talk")
    assert isinstance(b, PushToTalkWakeBackend)


def test_hey_jarvis_manifest_rejected() -> None:
    with pytest.raises(ValueError, match="PROHIBITED|NOT_COMMERCIAL|LICENSE"):
        WakeWordModelManifest(
            model_id="hey_jarvis",
            phrase="hey jarvis",
            framework="openWakeWord",
            framework_license="Apache-2.0",
            dataset_licenses=["CC-BY-NC-SA-4.0"],
            commercial_use_verified=True,
        ).validate_for_production()


def test_local_backend_requires_commercial_flag() -> None:
    with pytest.raises(ValueError, match="NOT_COMMERCIAL"):
        LocalWakeWordBackend(
            WakeWordModelManifest(
                model_id="jarvis_custom_v1",
                phrase="Jarvis",
                framework="openWakeWord",
                framework_license="Apache-2.0",
                commercial_use_verified=False,
            )
        )


def test_prohibited_model_ids_include_hey_jarvis() -> None:
    assert "hey_jarvis" in PROHIBITED_MODEL_IDS


def test_speech_formatter_segments() -> None:
    text = (
        "La calculadora ya esta abierta ahora mismo en tu escritorio. "
        "El volumen del sistema quedo en treinta y cinco por ciento exactamente."
    )
    # With packing-to-max, two long sentences may stay one job if they fit —
    # assert the splitter itself finds sentence boundaries.
    from jarvis_audio_contracts.speech_formatter import split_sentences

    parts = split_sentences(text)
    assert len(parts) >= 2
    chunks = SpeechFormatter.segment(text)
    assert chunks
    assert "calculadora" in chunks[0].lower()


def test_response_style_terse_for_app_open() -> None:
    style = ResponseStylePolicy().choose(intent="app.open")
    assert style == ResponseStyle.TERSE


def test_capability_matrix_marks_deferred_files() -> None:
    ctx = AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))
    matrix = build_capability_matrix(ctx)
    statuses = {row["tool_id"]: row["status"] for row in matrix["tools"]}
    for tool_id in DEFERRED_CATALOG_TOOLS:
        assert statuses[tool_id] == CapabilityStatus.DEFERRED.value
    assert CapabilityStatus.NOT_IMPLEMENTED.value in matrix["taxonomy"]


def test_session_starts_dormant_with_conversation() -> None:
    ctx = AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))
    runtime = ctx.create_session()
    # Global tool StateMachine stays IDLE; conversation activity is DORMANT.
    assert runtime.state_machine.state == AssistantState.IDLE
    assert runtime.conversation is not None
    assert runtime.conversation.activity == "DORMANT"
    assert runtime.audio is not None
    assert runtime.audio.intent_handler is not None
