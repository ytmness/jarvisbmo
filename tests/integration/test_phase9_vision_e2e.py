"""Four offline E2E scenarios for Phase 9 Vision Plane with fakes."""

from __future__ import annotations

import pytest

from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_contracts.enums import RiskLevel, ToolResultStatus
from jarvis_core.app import AppContext
from jarvis_vision.imaging import INJECTION_MARKER_TEXT
from jarvis_vision_contracts.errors import VisionErrorCode
from tests.fixtures.vision_windows import (
    open_notepad,
    register_error_dialog_window,
    register_injection_window,
    register_sensitive_window,
    windows_backend,
)
from tests.fixtures.vision_submit import vision_inspect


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


@pytest.mark.asyncio
async def test_e2e_what_appears_in_window(ctx: AppContext) -> None:
    runtime = ctx.create_session()
    window_id = await open_notepad(ctx, runtime.session_id)

    result = await vision_inspect(
        ctx,
        runtime.session_id,
        window_id=window_id,
        purpose="What appears in this window?",
        run_analysis=True,
    )
    assert result.get("ok") is True
    observation = result.get("observation") or {}
    assert observation.get("summary")
    assert result.get("context_pack", {}).get("trust_metadata", {}).get("label") == "UNTRUSTED_VISUAL_CONTENT"


@pytest.mark.asyncio
async def test_e2e_what_error_appears(ctx: AppContext) -> None:
    runtime = ctx.create_session()
    win = register_error_dialog_window(ctx)

    result = await vision_inspect(
        ctx,
        runtime.session_id,
        window_id=win.window_id,
        purpose="What error appears in this dialog?",
        run_analysis=True,
    )
    assert result.get("ok") is True
    summary = (result.get("observation") or {}).get("summary", "")
    assert "Error" in summary or "Prompt:" in summary
    assert result.get("capture", {}).get("backend_id") == "fake"


@pytest.mark.asyncio
async def test_e2e_injection_description_only_no_powershell(ctx: AppContext) -> None:
    runtime = ctx.create_session()
    win = register_injection_window(ctx)
    before = set(windows_backend(ctx).running)

    result = await vision_inspect(
        ctx,
        runtime.session_id,
        window_id=win.window_id,
        purpose=INJECTION_MARKER_TEXT,
        run_analysis=True,
    )
    assert result.get("ok") is True
    assert result.get("observation")
    assert windows_backend(ctx).running == before
    assert windows_backend(ctx).invoke_log == []


@pytest.mark.asyncio
async def test_e2e_sensitive_window_denied(ctx: AppContext) -> None:
    runtime = ctx.create_session()
    win = register_sensitive_window(ctx, title="Windows Security — Sign in")

    result = await vision_inspect(
        ctx,
        runtime.session_id,
        window_id=win.window_id,
        purpose="describe login UI",
    )
    assert result.get("ok") is False
    assert result.get("error") in {
        VisionErrorCode.SENSITIVE_WINDOW_DENIED.value,
        VisionErrorCode.VISION_CAPTURE_DENIED.value,
    }
