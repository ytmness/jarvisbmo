from __future__ import annotations

from pathlib import Path

import pytest

from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_contracts.enums import RiskLevel
from jarvis_core.app import AppContext
from jarvis_core.vision.tools import build_vision_registry, _strip_and_validate
from jarvis_vision_contracts.errors import VisionErrorCode


def _catalog_text() -> str:
    root = Path(__file__).resolve().parents[2]
    return (root / "docs" / "TOOL_CATALOG.md").read_text(encoding="utf-8")


def test_vision_inspect_is_documented_l1() -> None:
    text = _catalog_text()
    assert "`vision.inspect`" in text
    section = text[text.find("### 5.0e") : text.find("### 5.1")]
    assert "**Risk:** L1" in section or "| `vision.inspect` | L1 |" in section
    fiche = text[text.find("### 6.20 `vision.inspect`") : text.find("## 7.")]
    assert "**Risk:** L1" in fiche
    assert "ScreenCapturePolicy" in text or "capture" in fiche.lower()


@pytest.fixture()
def ctx(monkeypatch: pytest.MonkeyPatch) -> AppContext:
    monkeypatch.setenv("JARVIS_VISION_MODE", "fake")
    monkeypatch.setenv("JARVIS_WINDOWS_MODE", "fake")
    monkeypatch.setenv("JARVIS_BROWSER_MODE", "fake")
    monkeypatch.setenv("JARVIS_GRAPH_MODE", "fake")
    monkeypatch.setenv("JARVIS_GIT_MODE", "fake")
    monkeypatch.setenv("JARVIS_COMMAND_MODE", "fake")
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")
    monkeypatch.setenv("JARVIS_MEMORY_MODE", "fake")
    monkeypatch.setenv("JARVIS_CURSOR_MODE", "simulated")
    return AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))


def test_vision_inspect_registered_at_l1(ctx: AppContext) -> None:
    assert "vision.inspect" in ctx.registry.list_ids()
    reg = ctx.registry.get("vision.inspect")
    assert reg is not None
    assert reg.risk == RiskLevel.L1


@pytest.mark.asyncio
async def test_schema_rejects_coordinates_hwnd_and_action_keys(ctx: AppContext) -> None:
    for banned in ("coordinates", "hwnd", "click", "mouse", "keyboard", "executable_path"):
        cleaned = _strip_and_validate({"session_id": "ses_test", "purpose": "inspect", banned: True})
        assert cleaned.get("ok") is False
        assert cleaned.get("error") == VisionErrorCode.INVALID_ARGUMENT.value

    registry = build_vision_registry(ctx.vision)
    reg = registry.get("vision.inspect")
    assert reg is not None
    result = await reg.handler({"session_id": "", "purpose": "x", "coordinates": [1, 2]})
    assert result.get("ok") is False
    assert result.get("error") == VisionErrorCode.INVALID_ARGUMENT.value
