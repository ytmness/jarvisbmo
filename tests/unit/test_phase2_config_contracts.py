from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from jarvis_audio_contracts.models import AudioCaptureConfig, AudioDevice
from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_tool_sdk.diagnostics import build_diagnostic_registry


FIXTURES = Path(__file__).resolve().parents[2] / "packages" / "audio-contracts" / "fixtures"


def test_valid_audio_device_fixture() -> None:
    data = json.loads((FIXTURES / "valid" / "audio_device.json").read_text(encoding="utf-8"))
    device = AudioDevice.model_validate(data)
    assert device.kind.value == "input"
    assert "|" in device.signature


def test_invalid_audio_device_kind() -> None:
    data = json.loads((FIXTURES / "invalid" / "audio_device_bad_kind.json").read_text(encoding="utf-8"))
    with pytest.raises(ValidationError):
        AudioDevice.model_validate(data)


def test_valid_capture_config() -> None:
    data = json.loads((FIXTURES / "valid" / "audio_capture_config.json").read_text(encoding="utf-8"))
    cfg = AudioCaptureConfig.model_validate(data)
    assert cfg.sample_rate == 16000


def test_production_registry_omits_diagnostics() -> None:
    reg = build_diagnostic_registry(JarvisRuntimeConfig(environment=Environment.PRODUCTION))
    tools = set(reg.list_ids())
    assert "system.get_status" in tools
    assert "audio.stop" in tools
    assert not any(t.startswith("diagnostics.") for t in tools)


def test_development_registry_has_diagnostics() -> None:
    reg = build_diagnostic_registry(JarvisRuntimeConfig(environment=Environment.DEVELOPMENT))
    tools = set(reg.list_ids())
    assert "diagnostics.echo" in tools
    assert "diagnostics.require_confirmation" in tools
