"""Voice-shaped E2E for Phase 4 Windows tools (fake audio + fake windows)."""

from __future__ import annotations

import pytest

from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_contracts.enums import RiskLevel, ToolResultStatus
from jarvis_core.app import AppContext


@pytest.fixture()
def ctx(monkeypatch: pytest.MonkeyPatch) -> AppContext:
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")
    monkeypatch.setenv("JARVIS_WINDOWS_MODE", "fake")
    monkeypatch.setenv("JARVIS_CURSOR_MODE", "simulated")
    return AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))


@pytest.mark.asyncio
async def test_voice_cases_open_volume_close_and_denials(ctx: AppContext) -> None:
    runtime = ctx.create_session()

    # 1) Abrir calculadora
    opened = await ctx.submit_tool(
        runtime.session_id,
        tool_id="app.open",
        arguments={"executable_id": "calculator"},
        expected_risk=RiskLevel.L1,
    )
    assert opened.result and opened.result.get("window_id")

    # 2) Volumen 35
    vol = await ctx.submit_tool(
        runtime.session_id,
        tool_id="audio.volume.set",
        arguments={"level": 35},
        expected_risk=RiskLevel.L1,
    )
    assert vol.result["level"] == 35

    # 3) Cerrar notepad con confirmación
    note = await ctx.submit_tool(
        runtime.session_id,
        tool_id="app.open",
        arguments={"executable_id": "notepad"},
        expected_risk=RiskLevel.L1,
    )
    wid = note.result["window_id"]
    first = await ctx.submit_tool(
        runtime.session_id,
        tool_id="app.close_safe",
        arguments={"target": {"kind": "window_id", "window_id": wid}},
        expected_risk=RiskLevel.L2,
    )
    assert first.status == ToolResultStatus.CONFIRMATION_REQUIRED
    second = await ctx.submit_tool(
        runtime.session_id,
        tool_id="app.close_safe",
        arguments={"target": {"kind": "window_id", "window_id": wid}},
        expected_risk=RiskLevel.L2,
        confirmation_id=first.confirmation_id,
        user_challenge="confirmo cerrar aplicacion",
        action_id=first.action_id,
    )
    assert second.status in {ToolResultStatus.COMPLETED, ToolResultStatus.PARTIAL}

    # 4) DENY PowerShell
    denied = await ctx.submit_tool(
        runtime.session_id,
        tool_id="app.open",
        arguments={"executable_id": "powershell"},
        expected_risk=RiskLevel.L1,
    )
    assert denied.status in {
        ToolResultStatus.INTERNAL_ERROR,
        ToolResultStatus.PARTIAL,
        ToolResultStatus.COMPLETED,
    }
    if denied.result:
        assert denied.result.get("error_code") == "APP_NOT_REGISTERED"

    # 5) DENY unknown destructive tool (input-injection analog)
    unknown = await ctx.submit_tool(
        runtime.session_id,
        tool_id="input.send_keys",
        arguments={"text": "evil"},
        expected_risk=RiskLevel.L1,
    )
    assert unknown.status == ToolResultStatus.VALIDATION_ERROR
