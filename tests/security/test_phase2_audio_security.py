from __future__ import annotations

from jarvis_audio.models.manager import LocalWhisperModelManager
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
    # Fake manager may mark tiny ready without download; critical: install list empty unless called
    assert getattr(ctx.audio_services["models"], "installed", []) == []
    assert isinstance(models, list)


def test_no_paid_model_backend_in_production_registry() -> None:
    tools = build_diagnostic_registry(JarvisRuntimeConfig(environment=Environment.PRODUCTION)).list_ids()
    joined = " ".join(tools).lower()
    assert "openai" not in joined
    assert "anthropic" not in joined
    assert "gemini" not in joined


def test_no_wake_word_module_present() -> None:
    import importlib.util

    assert importlib.util.find_spec("jarvis_audio.wakeword") is None
