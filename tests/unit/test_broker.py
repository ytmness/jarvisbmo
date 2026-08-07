from __future__ import annotations

import pytest

from jarvis_contracts.enums import Requester, RiskLevel, ToolResultStatus
from jarvis_contracts.hashing import argument_hash
from jarvis_contracts.models import ConfirmationBinding, ToolRequest
from jarvis_events.bus import InMemoryEventBus
from jarvis_policy.engine import PolicyEngine
from jarvis_state.machine import StateMachine
from jarvis_tool_sdk.broker import ToolBroker
from jarvis_tool_sdk.diagnostics import build_diagnostic_registry


@pytest.fixture
def broker() -> ToolBroker:
    bus = InMemoryEventBus()
    sm = StateMachine(session_id="ses_b", bus=bus)
    return ToolBroker(
        registry=build_diagnostic_registry(),
        policy=PolicyEngine(),
        bus=bus,
        state_machine=sm,
    )


@pytest.mark.asyncio
async def test_echo(broker: ToolBroker) -> None:
    result = await broker.execute(
        ToolRequest(
            session_id="ses_b",
            tool_id="diagnostics.echo",
            arguments={"message": "ping"},
            expected_risk=RiskLevel.L0,
            requester=Requester.USER,
        )
    )
    assert result.status == ToolResultStatus.COMPLETED
    assert result.result == {"echo": "ping"}


@pytest.mark.asyncio
async def test_unknown_tool(broker: ToolBroker) -> None:
    result = await broker.execute(
        ToolRequest(
            session_id="ses_b",
            tool_id="windows.focus",
            arguments={},
            expected_risk=RiskLevel.L1,
            requester=Requester.USER,
        )
    )
    assert result.status == ToolResultStatus.VALIDATION_ERROR


@pytest.mark.asyncio
async def test_fail_tool(broker: ToolBroker) -> None:
    result = await broker.execute(
        ToolRequest(
            session_id="ses_b",
            tool_id="diagnostics.fail",
            arguments={"message": "boom"},
            expected_risk=RiskLevel.L0,
            requester=Requester.USER,
        )
    )
    assert result.status == ToolResultStatus.INTERNAL_ERROR


@pytest.mark.asyncio
async def test_timeout(broker: ToolBroker) -> None:
    result = await broker.execute(
        ToolRequest(
            session_id="ses_b",
            tool_id="diagnostics.wait",
            arguments={"ms": 200},
            expected_risk=RiskLevel.L0,
            requester=Requester.USER,
            deadline_ms=20,
        )
    )
    assert result.status == ToolResultStatus.TIMEOUT


@pytest.mark.asyncio
async def test_confirmation_flow(broker: ToolBroker) -> None:
    args = {"payload": "secret-ish"}
    first = await broker.execute(
        ToolRequest(
            session_id="ses_b",
            tool_id="diagnostics.require_confirmation",
            arguments=args,
            expected_risk=RiskLevel.L2,
            requester=Requester.USER,
            action_id="act_confirm_1",
        )
    )
    assert first.status == ToolResultStatus.CONFIRMATION_REQUIRED
    assert first.confirmation_id
    # recover to IDLE then re-submit with confirmation — after confirmation_required state is WAITING
    await broker.state_machine.recover() if False else None
    # From WAITING_CONFIRMATION we can execute after confirm
    second = await broker.execute(
        ToolRequest(
            session_id="ses_b",
            tool_id="diagnostics.require_confirmation",
            arguments=args,
            expected_risk=RiskLevel.L2,
            requester=Requester.USER,
            action_id="act_confirm_1",
            confirmation=ConfirmationBinding(
                confirmation_id=first.confirmation_id,
                argument_hash=argument_hash(args),
            ),
        ),
        user_challenge="confirmo diagnostics require_confirmation",
    )
    assert second.status == ToolResultStatus.COMPLETED
    assert second.result == {"applied": True, "payload": "secret-ish"}
