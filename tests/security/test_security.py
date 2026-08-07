from __future__ import annotations

import ast
from pathlib import Path

import pytest

from jarvis_core.api import assert_loopback_host
from jarvis_contracts.enums import Requester, RiskLevel, ToolResultStatus
from jarvis_contracts.models import ToolRequest
from jarvis_events.bus import InMemoryEventBus
from jarvis_policy.engine import PolicyEngine
from jarvis_state.machine import StateMachine
from jarvis_tool_sdk.broker import ToolBroker
from jarvis_tool_sdk.diagnostics import build_diagnostic_registry


def test_refuse_non_loopback_bind() -> None:
    with pytest.raises(RuntimeError):
        assert_loopback_host("0.0.0.0")
    with pytest.raises(RuntimeError):
        assert_loopback_host("192.168.1.10")


FORBIDDEN_CALLS = {"system", "eval", "exec"}


def test_no_shell_true_or_eval_in_source() -> None:
    roots = [Path("packages"), Path("services"), Path("apps"), Path("integrations")]
    offenders: list[str] = []
    for root in roots:
        for path in root.rglob("*.py"):
            if ".venv" in path.parts:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    # subprocess(..., shell=True)
                    for kw in getattr(node, "keywords", []):
                        if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                            offenders.append(f"{path}:shell=True")
                    if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_CALLS:
                        offenders.append(f"{path}:{node.func.id}()")
                    if isinstance(node.func, ast.Attribute) and node.func.attr == "system":
                        offenders.append(f"{path}:os.system")
    assert offenders == []


@pytest.mark.asyncio
async def test_unregistered_tool_denied() -> None:
    broker = ToolBroker(
        registry=build_diagnostic_registry(),
        policy=PolicyEngine(),
        bus=InMemoryEventBus(),
        state_machine=StateMachine(session_id="ses_sec"),
    )
    result = await broker.execute(
        ToolRequest(
            session_id="ses_sec",
            tool_id="not.registered",
            arguments={},
            expected_risk=RiskLevel.L0,
            requester=Requester.USER,
        )
    )
    assert result.status == ToolResultStatus.VALIDATION_ERROR


@pytest.mark.asyncio
async def test_no_execution_without_policy_decision() -> None:
    bus = InMemoryEventBus()
    broker = ToolBroker(
        registry=build_diagnostic_registry(),
        policy=PolicyEngine(),
        bus=bus,
        state_machine=StateMachine(session_id="ses_sec2", bus=bus),
    )
    await broker.execute(
        ToolRequest(
            session_id="ses_sec2",
            tool_id="diagnostics.echo",
            arguments={"message": "x"},
            expected_risk=RiskLevel.L0,
            requester=Requester.USER,
        )
    )
    types = [e.event_type for e in bus.history()]
    assert "policy.decided" in types
    assert types.index("policy.decided") < types.index("tool.started")


def test_data_dirs_gitignored() -> None:
    text = Path(".gitignore").read_text(encoding="utf-8")
    assert "data/database/*" in text
    assert "data/logs/*" in text
    assert "*.sqlite" in text or "*.sqlite3" in text
