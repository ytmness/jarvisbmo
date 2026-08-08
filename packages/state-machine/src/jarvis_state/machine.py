from __future__ import annotations

from dataclasses import dataclass, field

from jarvis_contracts.enums import AssistantState
from jarvis_contracts.models import EventEnvelope
from jarvis_events.bus import EventBus

ALLOWED: dict[AssistantState, frozenset[AssistantState]] = {
    AssistantState.DORMANT: frozenset(
        {
            AssistantState.AWAKE,
            AssistantState.LISTENING,  # PTT path
            AssistantState.IDLE,
            AssistantState.ERROR,
            AssistantState.CANCELLED,
        }
    ),
    AssistantState.AWAKE: frozenset(
        {
            AssistantState.LISTENING,
            AssistantState.CONVERSATION_ACTIVE,
            AssistantState.DORMANT,
            AssistantState.IDLE,
            AssistantState.CANCELLED,
            AssistantState.ERROR,
        }
    ),
    AssistantState.CONVERSATION_ACTIVE: frozenset(
        {
            AssistantState.LISTENING,
            AssistantState.THINKING,
            AssistantState.SPEAKING,
            AssistantState.EXECUTING,
            AssistantState.DORMANT,
            AssistantState.IDLE,
            AssistantState.CANCELLED,
            AssistantState.ERROR,
        }
    ),
    AssistantState.IDLE: frozenset(
        {
            AssistantState.DORMANT,
            AssistantState.AWAKE,
            AssistantState.CONVERSATION_ACTIVE,
            AssistantState.LISTENING,
            AssistantState.THINKING,
            AssistantState.EXECUTING,
            AssistantState.ERROR,
            AssistantState.CANCELLED,
        }
    ),
    AssistantState.LISTENING: frozenset(
        {
            AssistantState.TRANSCRIBING,
            AssistantState.THINKING,
            AssistantState.IDLE,
            AssistantState.CONVERSATION_ACTIVE,
            AssistantState.DORMANT,
            AssistantState.CANCELLED,
            AssistantState.ERROR,
        }
    ),
    AssistantState.TRANSCRIBING: frozenset(
        {
            AssistantState.THINKING,
            AssistantState.IDLE,
            AssistantState.CONVERSATION_ACTIVE,
            AssistantState.CANCELLED,
            AssistantState.ERROR,
        }
    ),
    AssistantState.THINKING: frozenset(
        {
            AssistantState.WAITING_CONFIRMATION,
            AssistantState.EXECUTING,
            AssistantState.SPEAKING,
            AssistantState.IDLE,
            AssistantState.CONVERSATION_ACTIVE,
            AssistantState.CANCELLED,
            AssistantState.ERROR,
        }
    ),
    AssistantState.WAITING_CONFIRMATION: frozenset(
        {
            AssistantState.LISTENING,
            AssistantState.EXECUTING,
            AssistantState.IDLE,
            AssistantState.CONVERSATION_ACTIVE,
            AssistantState.CANCELLED,
            AssistantState.ERROR,
        }
    ),
    AssistantState.EXECUTING: frozenset(
        {
            AssistantState.THINKING,
            AssistantState.SPEAKING,
            AssistantState.IDLE,
            AssistantState.CONVERSATION_ACTIVE,
            AssistantState.WAITING_CONFIRMATION,
            AssistantState.CANCELLED,
            AssistantState.ERROR,
        }
    ),
    AssistantState.SPEAKING: frozenset(
        {
            AssistantState.IDLE,
            AssistantState.LISTENING,
            AssistantState.CONVERSATION_ACTIVE,
            AssistantState.DORMANT,
            AssistantState.CANCELLED,
            AssistantState.ERROR,
        }
    ),
    AssistantState.CANCELLED: frozenset({AssistantState.IDLE, AssistantState.DORMANT}),
    AssistantState.ERROR: frozenset({AssistantState.IDLE, AssistantState.DORMANT}),
}


class InvalidTransitionError(Exception):
    def __init__(self, current: AssistantState, target: AssistantState) -> None:
        self.current = current
        self.target = target
        super().__init__(f"Invalid transition {current.value} -> {target.value}")


@dataclass
class StateMachine:
    session_id: str
    bus: EventBus | None = None
    state: AssistantState = AssistantState.IDLE
    history: list[tuple[AssistantState, AssistantState]] = field(default_factory=list)
    _busy_action_id: str | None = None
    _pending_confirmation_id: str | None = None

    def can_transition(self, target: AssistantState) -> bool:
        return target in ALLOWED[self.state]

    async def transition(
        self,
        target: AssistantState,
        *,
        reason: str,
        correlation_id: str | None = None,
        causation_id: str | None = None,
        action_id: str | None = None,
        confirmation_id: str | None = None,
    ) -> AssistantState:
        if not self.can_transition(target):
            if self.bus is not None:
                await self.bus.publish(
                    EventEnvelope(
                        event_type="state.transition_rejected",
                        session_id=self.session_id,
                        correlation_id=correlation_id,
                        causation_id=causation_id,
                        source="state_machine",
                        payload={
                            "from": self.state.value,
                            "to": target.value,
                            "reason": reason,
                        },
                    )
                )
            raise InvalidTransitionError(self.state, target)

        if target == AssistantState.EXECUTING:
            if self._busy_action_id is not None and action_id != self._busy_action_id:
                raise InvalidTransitionError(self.state, target)
            self._busy_action_id = action_id
        if target == AssistantState.WAITING_CONFIRMATION:
            if self._pending_confirmation_id is not None and confirmation_id != self._pending_confirmation_id:
                raise InvalidTransitionError(self.state, target)
            self._pending_confirmation_id = confirmation_id
        if target in {AssistantState.IDLE, AssistantState.CANCELLED, AssistantState.ERROR}:
            self._busy_action_id = None
            self._pending_confirmation_id = None

        previous = self.state
        self.state = target
        self.history.append((previous, target))
        if self.bus is not None:
            await self.bus.publish(
                EventEnvelope(
                    event_type="state.transitioned",
                    session_id=self.session_id,
                    correlation_id=correlation_id,
                    causation_id=causation_id,
                    source="state_machine",
                    payload={
                        "from": previous.value,
                        "to": target.value,
                        "reason": reason,
                        "action_id": action_id,
                        "confirmation_id": confirmation_id,
                    },
                )
            )
        return self.state

    async def cancel(self, *, correlation_id: str | None = None) -> AssistantState:
        if self.state in {
            AssistantState.THINKING,
            AssistantState.EXECUTING,
            AssistantState.WAITING_CONFIRMATION,
            AssistantState.SPEAKING,
            AssistantState.LISTENING,
            AssistantState.TRANSCRIBING,
        }:
            return await self.transition(
                AssistantState.CANCELLED,
                reason="cancelled",
                correlation_id=correlation_id,
            )
        if self.state == AssistantState.CANCELLED:
            return self.state
        raise InvalidTransitionError(self.state, AssistantState.CANCELLED)

    async def recover(self, *, correlation_id: str | None = None) -> AssistantState:
        if self.state in {AssistantState.ERROR, AssistantState.CANCELLED}:
            return await self.transition(
                AssistantState.IDLE,
                reason="recover",
                correlation_id=correlation_id,
            )
        raise InvalidTransitionError(self.state, AssistantState.IDLE)
