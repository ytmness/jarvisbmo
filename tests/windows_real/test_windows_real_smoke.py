"""Real Windows UIA tests — opt-in with marker windows_real."""

from __future__ import annotations

import os

import pytest

from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_contracts.enums import RiskLevel, ToolResultStatus
from jarvis_core.app import AppContext

pytestmark = pytest.mark.windows_real


@pytest.fixture()
def ctx(monkeypatch: pytest.MonkeyPatch) -> AppContext:
    monkeypatch.setenv("JARVIS_WINDOWS_MODE", "real")
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")
    monkeypatch.setenv("JARVIS_ENV", "test")
    # Ensure create does not force fake due to pytest
    monkeypatch.delenv("JARVIS_WINDOWS_MODE", raising=False)
    monkeypatch.setenv("JARVIS_WINDOWS_MODE", "real")
    return AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))


@pytest.mark.asyncio
async def test_real_calculator_and_volume_restore(ctx: AppContext) -> None:
    if os.environ.get("JARVIS_WINDOWS_MODE") != "real":
        pytest.skip("real mode required")
    runtime = ctx.create_session()
    before = await ctx.submit_tool(
        runtime.session_id, tool_id="audio.volume.get", arguments={}, expected_risk=RiskLevel.L0
    )
    prev = int(before.result["level"])
    try:
        opened = await ctx.submit_tool(
            runtime.session_id,
            tool_id="app.open",
            arguments={"executable_id": "calculator"},
            expected_risk=RiskLevel.L1,
            deadline_ms=60_000,
        )
        assert opened.status in {ToolResultStatus.COMPLETED, ToolResultStatus.PARTIAL}
        assert opened.result.get("window_id")
        wid = opened.result["window_id"]
        listed = await ctx.submit_tool(
            runtime.session_id, tool_id="window.list", arguments={}, expected_risk=RiskLevel.L0
        )
        assert listed.status == ToolResultStatus.COMPLETED
        await ctx.submit_tool(
            runtime.session_id,
            tool_id="window.focus",
            arguments={"window_id": wid},
            expected_risk=RiskLevel.L1,
        )
        inspected = await ctx.submit_tool(
            runtime.session_id,
            tool_id="ui.inspect",
            arguments={"window_id": wid, "max_depth": 3},
            expected_risk=RiskLevel.L0,
            deadline_ms=60_000,
        )
        assert inspected.status == ToolResultStatus.COMPLETED
        first = await ctx.submit_tool(
            runtime.session_id,
            tool_id="app.close_safe",
            arguments={"target": {"kind": "window_id", "window_id": wid}},
            expected_risk=RiskLevel.L2,
        )
        assert first.status == ToolResultStatus.CONFIRMATION_REQUIRED
        await ctx.submit_tool(
            runtime.session_id,
            tool_id="app.close_safe",
            arguments={"target": {"kind": "window_id", "window_id": wid}},
            expected_risk=RiskLevel.L2,
            confirmation_id=first.confirmation_id,
            user_challenge="confirmo cerrar aplicacion",
            action_id=first.action_id,
            deadline_ms=60_000,
        )
        target = 35 if prev != 35 else 36
        await ctx.submit_tool(
            runtime.session_id,
            tool_id="audio.volume.set",
            arguments={"level": target},
            expected_risk=RiskLevel.L1,
        )
    finally:
        await ctx.submit_tool(
            runtime.session_id,
            tool_id="audio.volume.set",
            arguments={"level": prev},
            expected_risk=RiskLevel.L1,
        )
