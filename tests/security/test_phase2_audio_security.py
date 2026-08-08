from __future__ import annotations

import importlib.util

import pytest

from jarvis_audio.models.manager import LocalWhisperModelManager
from jarvis_audio.wakeword import LocalWakeWordBackend, WakeWordModelManifest, build_wake_backend
from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_core.app import AppContext
from jarvis_tool_sdk.diagnostics import build_diagnostic_registry


def test_startup_does_not_download_models(tmp_path) -> None:
    mgr = LocalWhisperModelManager(tmp_path, allow_download=False)
    listed = mgr.list_models()
    assert all(item.get("status") == "missing" or item.get("verified") is False for item in listed)
    assert not any((tmp_path / n).exists() for n in ("tiny", "base", "small"))


def test_app_create_does_not_install_models(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")
    ctx = AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))
    models = ctx.audio_services["models"].list_models()
    assert getattr(ctx.audio_services["models"], "installed", []) == []
    assert isinstance(models, list)


def test_no_paid_model_backend_in_production_registry() -> None:
    tools = build_diagnostic_registry(JarvisRuntimeConfig(environment=Environment.PRODUCTION)).list_ids()
    joined = " ".join(tools).lower()
    assert "openai" not in joined
    assert "anthropic" not in joined
    assert "gemini" not in joined


def test_wakeword_module_present_but_nc_models_unloadable() -> None:
    """Phase 10: wakeword package exists; NonCommercial / hey_jarvis cannot load."""
    assert importlib.util.find_spec("jarvis_audio.wakeword") is not None
    with pytest.raises(ValueError):
        WakeWordModelManifest(
            model_id="hey_jarvis",
            phrase="hey jarvis",
            framework="openWakeWord",
            framework_license="Apache-2.0",
            dataset_licenses=["CC-BY-NC-SA-4.0"],
            commercial_use_verified=True,
        ).validate_for_production()
    with pytest.raises(ValueError):
        LocalWakeWordBackend(
            WakeWordModelManifest(
                model_id="community_unknown",
                phrase="Jarvis",
                framework="openWakeWord",
                framework_license="Apache-2.0",
                dataset_licenses=["unknown"],
                commercial_use_verified=True,
            )
        )
    backend = build_wake_backend("push_to_talk")
    assert backend.kind.value == "push_to_talk"
