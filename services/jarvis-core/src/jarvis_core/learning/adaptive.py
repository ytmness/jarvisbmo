"""Adaptive assistant — propose, never silently learn. Disabled by default."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from jarvis_contracts.ids import new_id
from jarvis_core.learning.contracts import (
    AssistantAdaptationStats,
    ImprovementSuggestion,
    LearningLimits,
    SkillStep,
)
from jarvis_core.learning.security import DEFAULT_LIMITS


class AdaptiveAssistant:
    def __init__(
        self,
        db: Any,
        *,
        limits: LearningLimits | None = None,
    ) -> None:
        self.db = db
        self.limits = limits or DEFAULT_LIMITS
        self._sequence_counts: dict[tuple[str, ...], int] = defaultdict(int)
        self._correction_counts: dict[str, int] = defaultdict(int)
        self._pending: ImprovementSuggestion | None = None

    @property
    def pending(self) -> ImprovementSuggestion | None:
        return self._pending

    def note_correction(self, trigger: str) -> ImprovementSuggestion | None:
        self._correction_counts[trigger] += 1
        if not self.limits.adaptive_suggestions_enabled:
            return None
        if self._correction_counts[trigger] < 3:
            return None
        suggestion = ImprovementSuggestion(
            suggestion_id=new_id("improve"),
            kind="skill_from_repetition",
            summary=f"Parece que cuando dices '{trigger}' sueles corregirme. ¿Quieres que lo recuerde?",
            proposed_skill_name=trigger,
        )
        self._pending = suggestion
        return suggestion

    def note_sequence(self, tools: list[str]) -> ImprovementSuggestion | None:
        if len(tools) < 2:
            return None
        key = tuple(tools)
        self._sequence_counts[key] += 1
        if not self.limits.adaptive_suggestions_enabled:
            return None
        if self._sequence_counts[key] < 3:
            return None
        suggestion = ImprovementSuggestion(
            suggestion_id=new_id("improve"),
            kind="skill_from_repetition",
            summary=(
                "Has repetido la misma secuencia varias veces. "
                "¿Quieres que la guarde como una rutina?"
            ),
            proposed_skill_name="rutina frecuente",
            proposed_steps=[SkillStep(tool=t, args={}) for t in tools],
        )
        self._pending = suggestion
        return suggestion

    def suggest_missing_capability(self, capability: str) -> ImprovementSuggestion | None:
        if not self.limits.adaptive_suggestions_enabled:
            return None
        suggestion = ImprovementSuggestion(
            suggestion_id=new_id("improve"),
            kind="missing_capability",
            summary=(
                f"No tengo una capability para {capability}. "
                "Puedo preparar una propuesta de mejora para Developer Mode."
            ),
        )
        self._pending = suggestion
        return suggestion

    def resolve(self, *, accept: bool) -> dict[str, Any]:
        if self._pending is None:
            return {"handled": True, "speak_text": "No hay sugerencia pendiente."}
        suggestion = self._pending
        self._pending = None
        if accept:
            self.db.bump_adaptation_stat("suggestions_accepted", delta=1)
            return {
                "handled": True,
                "speak_text": "De acuerdo.",
                "suggestion": suggestion.model_dump(mode="json"),
                "bridge_developer": suggestion.kind == "missing_capability",
            }
        self.db.bump_adaptation_stat("suggestions_rejected", delta=1)
        return {"handled": True, "speak_text": "Entendido, no lo guardo."}

    def stats(self) -> AssistantAdaptationStats:
        return self.db.get_adaptation_stats()
