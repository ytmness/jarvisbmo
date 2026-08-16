"""Conversation-specific state machine (orthogonal to tool AssistantState)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class ConversationState(StrEnum):
    DORMANT = "DORMANT"
    AWAKE = "AWAKE"
    LISTENING = "LISTENING"
    TRANSCRIBING = "TRANSCRIBING"
    ROUTING = "ROUTING"
    THINKING = "THINKING"
    EXECUTING = "EXECUTING"
    SPEAKING = "SPEAKING"
    WAITING_FOLLOWUP = "WAITING_FOLLOWUP"
    SLEEPING = "SLEEPING"
    CANCELLED = "CANCELLED"
    ERROR = "ERROR"


CONVERSATION_ALLOWED: dict[ConversationState, frozenset[ConversationState]] = {
    ConversationState.DORMANT: frozenset(
        {
            ConversationState.AWAKE,
            ConversationState.LISTENING,
            ConversationState.CANCELLED,
            ConversationState.ERROR,
        }
    ),
    ConversationState.AWAKE: frozenset(
        {
            ConversationState.LISTENING,
            ConversationState.WAITING_FOLLOWUP,
            ConversationState.DORMANT,
            ConversationState.SLEEPING,
            ConversationState.CANCELLED,
            ConversationState.ERROR,
        }
    ),
    ConversationState.LISTENING: frozenset(
        {
            ConversationState.TRANSCRIBING,
            ConversationState.SPEAKING,
            ConversationState.WAITING_FOLLOWUP,
            ConversationState.SLEEPING,
            ConversationState.DORMANT,
            ConversationState.CANCELLED,
            ConversationState.ERROR,
        }
    ),
    ConversationState.TRANSCRIBING: frozenset(
        {
            ConversationState.ROUTING,
            ConversationState.WAITING_FOLLOWUP,
            ConversationState.DORMANT,
            ConversationState.CANCELLED,
            ConversationState.ERROR,
        }
    ),
    ConversationState.ROUTING: frozenset(
        {
            ConversationState.THINKING,
            ConversationState.EXECUTING,
            ConversationState.SPEAKING,
            ConversationState.WAITING_FOLLOWUP,
            ConversationState.SLEEPING,
            ConversationState.DORMANT,
            ConversationState.CANCELLED,
            ConversationState.ERROR,
        }
    ),
    ConversationState.THINKING: frozenset(
        {
            ConversationState.EXECUTING,
            ConversationState.SPEAKING,
            ConversationState.WAITING_FOLLOWUP,
            ConversationState.CANCELLED,
            ConversationState.ERROR,
        }
    ),
    ConversationState.EXECUTING: frozenset(
        {
            ConversationState.THINKING,
            ConversationState.SPEAKING,
            ConversationState.WAITING_FOLLOWUP,
            ConversationState.CANCELLED,
            ConversationState.ERROR,
        }
    ),
    ConversationState.SPEAKING: frozenset(
        {
            ConversationState.WAITING_FOLLOWUP,
            ConversationState.LISTENING,
            ConversationState.DORMANT,
            ConversationState.SLEEPING,
            ConversationState.CANCELLED,
            ConversationState.ERROR,
        }
    ),
    ConversationState.WAITING_FOLLOWUP: frozenset(
        {
            ConversationState.LISTENING,
            ConversationState.AWAKE,
            ConversationState.DORMANT,
            ConversationState.SLEEPING,
            ConversationState.CANCELLED,
            ConversationState.ERROR,
        }
    ),
    ConversationState.SLEEPING: frozenset({ConversationState.DORMANT}),
    ConversationState.CANCELLED: frozenset({ConversationState.DORMANT, ConversationState.WAITING_FOLLOWUP}),
    ConversationState.ERROR: frozenset({ConversationState.DORMANT, ConversationState.WAITING_FOLLOWUP}),
}


class ConversationTransitionError(Exception):
    def __init__(self, current: ConversationState, target: ConversationState) -> None:
        self.current = current
        self.target = target
        super().__init__(f"Invalid conversation transition {current.value} -> {target.value}")


@dataclass
class ConversationStateMachine:
    """Tracks conversational UX state without replacing the tool AssistantState machine."""

    session_id: str
    state: ConversationState = ConversationState.DORMANT
    history: list[tuple[ConversationState, ConversationState]] = field(default_factory=list)
    last_reason: str | None = None

    def can_transition(self, target: ConversationState) -> bool:
        return target in CONVERSATION_ALLOWED[self.state]

    def transition(self, target: ConversationState, *, reason: str = "") -> ConversationState:
        if not self.can_transition(target):
            raise ConversationTransitionError(self.state, target)
        previous = self.state
        self.state = target
        self.last_reason = reason or None
        self.history.append((previous, target))
        if len(self.history) > 64:
            del self.history[:-64]
        return self.state

    def force(self, target: ConversationState, *, reason: str = "force") -> ConversationState:
        previous = self.state
        self.state = target
        self.last_reason = reason
        self.history.append((previous, target))
        return self.state

    def to_public(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "state": self.state.value,
            "last_reason": self.last_reason,
            "history_tail": [
                {"from": a.value, "to": b.value} for a, b in self.history[-8:]
            ],
        }
