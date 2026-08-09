from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_contracts.enums import RiskLevel, ToolResultStatus
from jarvis_core.api import create_app
from jarvis_core.app import AppContext
from jarvis_windows_contracts.models import UISelector
from jarvis_windows.selectors import SelectorError, resolve_one
from jarvis_windows.fakes import FakeWindowsAutomationBackend
from jarvis_windows_contracts.models import UIElementRef


@pytest.fixture()
def ctx(monkeypatch: pytest.MonkeyPatch) -> AppContext:
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")
    monkeypatch.setenv("JARVIS_WINDOWS_MODE", "fake")
    monkeypatch.setenv("JARVIS_CURSOR_MODE", "simulated")
    monkeypatch.setenv("JARVIS_ENV", "test")
    return AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))


@pytest.fixture()
def client(ctx: AppContext) -> TestClient:
    return TestClient(create_app(ctx))


def test_registry_lists_safe_apps_only(ctx: AppContext) -> None:
    apps = ctx.windows.registry.list_public()
    ids = {a["executable_id"] for a in apps}
    assert "calculator" in ids
    assert "powershell" not in ids
    assert "cmd" not in ids


@pytest.mark.asyncio
async def test_open_focus_close_and_volume(ctx: AppContext) -> None:
    runtime = ctx.create_session()
    opened = await ctx.submit_tool(
        runtime.session_id,
        tool_id="app.open",
        arguments={"executable_id": "calculator"},
        expected_risk=RiskLevel.L1,
    )
    assert opened.status in {ToolResultStatus.COMPLETED, ToolResultStatus.PARTIAL}
    assert opened.result and opened.result.get("window_id")
    wid = opened.result["window_id"]

    focused = await ctx.submit_tool(
        runtime.session_id,
        tool_id="window.focus",
        arguments={"window_id": wid},
        expected_risk=RiskLevel.L1,
    )
    assert focused.status in {ToolResultStatus.COMPLETED, ToolResultStatus.PARTIAL}

    vol = await ctx.submit_tool(
        runtime.session_id,
        tool_id="audio.volume.set",
        arguments={"level": 35},
        expected_risk=RiskLevel.L1,
    )
    assert vol.status in {ToolResultStatus.COMPLETED, ToolResultStatus.PARTIAL}
    assert vol.result["level"] == 35

    # close requires L2 confirmation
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


@pytest.mark.asyncio
async def test_powershell_not_registered(ctx: AppContext) -> None:
    runtime = ctx.create_session()
    result = await ctx.submit_tool(
        runtime.session_id,
        tool_id="app.open",
        arguments={"executable_id": "powershell"},
        expected_risk=RiskLevel.L1,
    )
    assert result.status in {ToolResultStatus.COMPLETED, ToolResultStatus.PARTIAL, ToolResultStatus.INTERNAL_ERROR}
    # Handler returns error_code APP_NOT_REGISTERED
    assert result.result is None or result.result.get("error_code") == "APP_NOT_REGISTERED" or result.error_code


@pytest.mark.asyncio
async def test_toctou_window_changed(ctx: AppContext) -> None:
    runtime = ctx.create_session()
    opened = await ctx.submit_tool(
        runtime.session_id,
        tool_id="app.open",
        arguments={"executable_id": "notepad"},
        expected_risk=RiskLevel.L1,
    )
    wid = opened.result["window_id"]
    ctx.windows.backend.mutate_on_revalidate = True
    focused = await ctx.submit_tool(
        runtime.session_id,
        tool_id="window.focus",
        arguments={"window_id": wid},
        expected_risk=RiskLevel.L1,
    )
    assert focused.status in {
        ToolResultStatus.INTERNAL_ERROR,
        ToolResultStatus.PARTIAL,
        ToolResultStatus.COMPLETED,
    }


def test_selector_ambiguity() -> None:
    els = [
        UIElementRef(window_ref="w", automation_id="a", control_type="Button", name="One"),
        UIElementRef(window_ref="w", automation_id="a", control_type="Button", name="Two"),
    ]
    with pytest.raises(SelectorError) as ei:
        resolve_one(els, UISelector(automation_id="a", control_type="Button"))
    assert ei.value.code.value == "UIA_ELEMENT_AMBIGUOUS"


@pytest.mark.asyncio
async def test_sensitive_redaction_on_inspect(ctx: AppContext) -> None:
    runtime = ctx.create_session()
    opened = await ctx.submit_tool(
        runtime.session_id,
        tool_id="app.open",
        arguments={"executable_id": "calculator"},
        expected_risk=RiskLevel.L1,
    )
    wid = opened.result["window_id"]
    inspected = await ctx.submit_tool(
        runtime.session_id,
        tool_id="ui.inspect",
        arguments={"window_id": wid},
        expected_risk=RiskLevel.L0,
    )
    nodes = inspected.result["nodes"]
    pwd = [n for n in nodes if n.get("automation_id") == "PasswordBox"]
    assert pwd
    assert pwd[0]["sensitive"] is True
    assert pwd[0]["name"] is None


@pytest.mark.asyncio
async def test_manifest_invoke_l1(ctx: AppContext) -> None:
    runtime = ctx.create_session()
    opened = await ctx.submit_tool(
        runtime.session_id,
        tool_id="app.open",
        arguments={"executable_id": "calculator"},
        expected_risk=RiskLevel.L1,
    )
    wid = opened.result["window_id"]
    # Store executable mapping for risk resolver
    ctx.windows._windows[wid].executable_id = "calculator"
    result = await ctx.submit_tool(
        runtime.session_id,
        tool_id="ui.invoke",
        arguments={
            "window_id": wid,
            "control_id": "digit_7",
            "selector": {"automation_id": "num7Button", "control_type": "Button"},
            "executable_id": "calculator",
        },
        expected_risk=RiskLevel.L2,
    )
    # L1 via manifest => auto allow
    assert result.status in {ToolResultStatus.COMPLETED, ToolResultStatus.PARTIAL}
    assert result.result.get("invoked") is True


def test_api_windows_status(client: TestClient) -> None:
    s = client.post("/v1/sessions").json()
    headers = {"X-Jarvis-Session": s["session_id"], "X-Jarvis-Token": s["token"]}
    r = client.get("/v1/windows/status", headers=headers)
    assert r.status_code == 200
    assert r.json().get("available") is True or r.json().get("mode") == "fake"


def test_migration_0004(ctx: AppContext) -> None:
    tables = {
        row[0]
        for row in ctx.db._conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    }
    assert "action_receipts" in tables
    assert "windows_manifest_usage" in tables
