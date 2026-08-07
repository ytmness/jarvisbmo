from __future__ import annotations

import pytest

from jarvis_contracts.enums import AssistantState
from jarvis_events.bus import InMemoryEventBus
from jarvis_state.machine import InvalidTransitionError, StateMachine


@pytest.fixture
def sm() -> StateMachine:
    return StateMachine(session_id="ses_test", bus=InMemoryEventBus())


@pytest.mark.asyncio
async def test_normal_flow(sm: StateMachine) -> None:
    await sm.transition(AssistantState.LISTENING, reason="start")
    await sm.transition(AssistantState.TRANSCRIBING, reason="speech")
    await sm.transition(AssistantState.THINKING, reason="intent")
    await sm.transition(AssistantState.EXECUTING, reason="tool", action_id="act_1")
    await sm.transition(AssistantState.IDLE, reason="done")
    assert sm.state == AssistantState.IDLE
    assert len(sm.history) == 5


@pytest.mark.asyncio
async def test_cancel_during_thinking(sm: StateMachine) -> None:
    await sm.transition(AssistantState.THINKING, reason="x")
    await sm.cancel()
    assert sm.state == AssistantState.CANCELLED
    await sm.recover()
    assert sm.state == AssistantState.IDLE


@pytest.mark.asyncio
async def test_cancel_during_executing(sm: StateMachine) -> None:
    await sm.transition(AssistantState.THINKING, reason="x")
    await sm.transition(AssistantState.EXECUTING, reason="y", action_id="act_1")
    await sm.cancel()
    assert sm.state == AssistantState.CANCELLED


@pytest.mark.asyncio
async def test_error_then_recover(sm: StateMachine) -> None:
    await sm.transition(AssistantState.ERROR, reason="boom")
    await sm.recover()
    assert sm.state == AssistantState.IDLE


@pytest.mark.asyncio
async def test_confirmation_accepted_path(sm: StateMachine) -> None:
    await sm.transition(AssistantState.THINKING, reason="x")
    await sm.transition(
        AssistantState.WAITING_CONFIRMATION,
        reason="need",
        confirmation_id="cnf_1",
    )
    await sm.transition(AssistantState.EXECUTING, reason="ok", action_id="act_1")
    assert sm.state == AssistantState.EXECUTING


@pytest.mark.asyncio
async def test_invalid_transition_emits_and_keeps_state(sm: StateMachine) -> None:
    bus = sm.bus
    assert bus is not None
    with pytest.raises(InvalidTransitionError):
        await sm.transition(AssistantState.SPEAKING, reason="bad")
    assert sm.state == AssistantState.IDLE
    rejected = [e for e in bus.history() if e.event_type == "state.transition_rejected"]
    assert len(rejected) == 1


@pytest.mark.asyncio
async def test_out_of_order_events_rejected(sm: StateMachine) -> None:
    await sm.transition(AssistantState.LISTENING, reason="x")
    with pytest.raises(InvalidTransitionError):
        await sm.transition(AssistantState.EXECUTING, reason="skip")
