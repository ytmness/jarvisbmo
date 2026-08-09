"""Phase 11 — Teach Mode, Learned Skills & Adaptive Assistant."""

from jarvis_core.learning.adaptive import AdaptiveAssistant
from jarvis_core.learning.app_enrollment import ApplicationEnrollmentService, InstalledApplicationDiscovery
from jarvis_core.learning.classifier import LearningIntentClassifier
from jarvis_core.learning.compiler import SkillCompiler
from jarvis_core.learning.contracts import (
    AssistantAdaptationStats,
    LearnedAlias,
    LearnedSkill,
    LearningIntent,
    LearningLimits,
    SkillMatchKind,
    TeachSessionState,
)
from jarvis_core.learning.correction import CorrectionHandler
from jarvis_core.learning.executor import SkillExecutor
from jarvis_core.learning.persona_learning import PersonaLearningService
from jarvis_core.learning.repository import LearnedSkillRepository
from jarvis_core.learning.resolver import LearnedBehaviorResolver
from jarvis_core.learning.service import LearnedSkillService
from jarvis_core.learning.teach_session import TeachSessionManager
from jarvis_core.learning.validator import SkillValidationError, SkillValidator
from jarvis_core.learning.vocabulary import UserVocabulary

__all__ = [
    "AdaptiveAssistant",
    "ApplicationEnrollmentService",
    "AssistantAdaptationStats",
    "CorrectionHandler",
    "InstalledApplicationDiscovery",
    "LearnedAlias",
    "LearnedBehaviorResolver",
    "LearnedSkill",
    "LearnedSkillRepository",
    "LearnedSkillService",
    "LearningIntent",
    "LearningIntentClassifier",
    "LearningLimits",
    "PersonaLearningService",
    "SkillCompiler",
    "SkillExecutor",
    "SkillMatchKind",
    "SkillValidationError",
    "SkillValidator",
    "TeachSessionManager",
    "TeachSessionState",
    "UserVocabulary",
]
