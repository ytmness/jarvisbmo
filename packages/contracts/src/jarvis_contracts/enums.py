from __future__ import annotations

from enum import StrEnum


class AssistantState(StrEnum):
    DORMANT = "DORMANT"
    AWAKE = "AWAKE"
    CONVERSATION_ACTIVE = "CONVERSATION_ACTIVE"
    IDLE = "IDLE"
    LISTENING = "LISTENING"
    TRANSCRIBING = "TRANSCRIBING"
    THINKING = "THINKING"
    WAITING_CONFIRMATION = "WAITING_CONFIRMATION"
    EXECUTING = "EXECUTING"
    SPEAKING = "SPEAKING"
    CANCELLED = "CANCELLED"
    ERROR = "ERROR"


class CapabilityStatus(StrEnum):
    SUPPORTED = "SUPPORTED"
    NOT_IMPLEMENTED = "NOT_IMPLEMENTED"
    POLICY_DENIED = "POLICY_DENIED"
    APP_NOT_REGISTERED = "APP_NOT_REGISTERED"
    ACTION_REQUIRES_CONFIRMATION = "ACTION_REQUIRES_CONFIRMATION"
    BACKEND_UNAVAILABLE = "BACKEND_UNAVAILABLE"
    MODEL_CAPABILITY_UNKNOWN = "MODEL_CAPABILITY_UNKNOWN"
    NETWORK_UNAVAILABLE = "NETWORK_UNAVAILABLE"
    AUTHENTICATION_REQUIRED = "AUTHENTICATION_REQUIRED"
    DEFERRED = "DEFERRED"
    REGISTERED_NOT_IMPLEMENTED = "REGISTERED_NOT_IMPLEMENTED"
    DISABLED = "DISABLED"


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
