"""AI provider contracts for Jarvis Phase 3 (+ Stage 1 multi-model)."""

from jarvis_ai_contracts.deep_reasoning import (
    BoundedDeepContext,
    DeepReasoningBackend,
    DeepReasoningEvent,
    DeepReasoningEventType,
)
from jarvis_ai_contracts.delegation import (
    DeepTaskResult,
    DelegatedTask,
    DelegatedTaskStatus,
)
from jarvis_ai_contracts.episodic import (
    ConsolidationAction,
    ConsolidationProposal,
    EpisodicEvent,
    EpisodicEventKind,
    EpisodicJournal,
    MemoryConsolidator,
)
from jarvis_ai_contracts.models import (
    AgentProfile,
    ModelCatalogEntry,
    ModelSelection,
    ProviderEvent,
    ProviderEventType,
    ProviderUsage,
    TimeoutPolicy,
    ToolProposal,
)
from jarvis_ai_contracts.persona import JarvisPersona, VoicePersona, load_persona
from jarvis_ai_contracts.persona_profile import (
    IdentityProjection,
    PersonaProfile,
    ResponseStyleProjection,
    SoulProjection,
    UserProjection,
)
from jarvis_ai_contracts.realtime import (
    BoundedRealtimeContext,
    ConversationBackendKind,
    RealtimeConversationBackend,
    RealtimeConversationEvent,
    RealtimeEventType,
)
from jarvis_ai_contracts.task_routing import TaskComplexity, TaskRoute, TaskRouteKind
from jarvis_ai_contracts.tool_intent import ToolIntentProposal

__all__ = [
    "AgentProfile",
    "BoundedDeepContext",
    "BoundedRealtimeContext",
    "ConsolidationAction",
    "ConsolidationProposal",
    "ConversationBackendKind",
    "DeepReasoningBackend",
    "DeepReasoningEvent",
    "DeepReasoningEventType",
    "DeepTaskResult",
    "DelegatedTask",
    "DelegatedTaskStatus",
    "EpisodicEvent",
    "EpisodicEventKind",
    "EpisodicJournal",
    "IdentityProjection",
    "JarvisPersona",
    "MemoryConsolidator",
    "ModelCatalogEntry",
    "ModelSelection",
    "PersonaProfile",
    "ProviderEvent",
    "ProviderEventType",
    "ProviderUsage",
    "RealtimeConversationBackend",
    "RealtimeConversationEvent",
    "RealtimeEventType",
    "ResponseStyleProjection",
    "SoulProjection",
    "TaskComplexity",
    "TaskRoute",
    "TaskRouteKind",
    "TimeoutPolicy",
    "ToolIntentProposal",
    "ToolProposal",
    "UserProjection",
    "VoicePersona",
    "load_persona",
]
