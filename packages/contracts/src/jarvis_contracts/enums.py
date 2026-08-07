from __future__ import annotations

from enum import StrEnum


class AssistantState(StrEnum):
    IDLE = "IDLE"
    LISTENING = "LISTENING"
    TRANSCRIBING = "TRANSCRIBING"
    THINKING = "THINKING"
    WAITING_CONFIRMATION = "WAITING_CONFIRMATION"
    EXECUTING = "EXECUTING"
    SPEAKING = "SPEAKING"
    CANCELLED = "CANCELLED"
    ERROR = "ERROR"


class RiskLevel(StrEnum):
    L0 = "L0"
    L1 = "L1"
    L2 = "L2"
    L3 = "L3"
    L4 = "L4"


class Requester(StrEnum):
    USER = "user"
    ADAPTER = "adapter"
    SYSTEM = "system"


class ToolResultStatus(StrEnum):
    COMPLETED = "completed"
    POLICY_DENIED = "policy_denied"
    CONFIRMATION_REQUIRED = "confirmation_required"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"
    VALIDATION_ERROR = "validation_error"
    INTERNAL_ERROR = "internal_error"
    PARTIAL = "partial"


class PolicyVerdict(StrEnum):
    ALLOW = "allow"
    DENY = "deny"
    REQUIRE_CONFIRMATION = "require_confirmation"
