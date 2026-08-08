from __future__ import annotations

import re
from typing import Iterable

from jarvis_vision_contracts.models import GroundedVisualElement, VisualObservation
from jarvis_windows_contracts.models import UIElementRef


def _norm(value: str | None) -> str:
    return re.sub(r"\s+", " ", (value or "").strip().lower())


class VisualGroundingService:
    """Correlate model observations with UIA elements. No click/action paths."""

    def ground(
        self,
        observation: VisualObservation,
        elements: Iterable[UIElementRef],
        *,
        target_window: str | None = None,
    ) -> list[GroundedVisualElement]:
        indexed = list(elements)
        results: list[GroundedVisualElement] = []
        refs = list(observation.referenced_elements)
        for item in observation.observations:
            if item.referenced_name:
                refs.append(item.referenced_name)

        seen: set[str] = set()
        for ref in refs:
            key = _norm(ref)
            if not key or key in seen:
                continue
            seen.add(key)
            match, fields, confidence = self._match(key, indexed)
            results.append(
                GroundedVisualElement(
                    observation_ref=ref,
                    element_ref=match,
                    correlation_confidence=confidence,
                    matching_fields=fields,
                    target_window=target_window,
                    grounded=match is not None,
                )
            )
        return results

    @staticmethod
    def _match(
        ref: str,
        elements: list[UIElementRef],
    ) -> tuple[UIElementRef | None, list[str], float]:
        best: UIElementRef | None = None
        best_fields: list[str] = []
        best_score = 0.0

        for el in elements:
            if el.sensitive:
                continue
            fields: list[str] = []
            score = 0.0
            name = _norm(el.name)
            auto = _norm(el.automation_id)
            if name and (ref == name or ref in name or name in ref):
                fields.append("name")
                score = max(score, 0.9 if ref == name else 0.75)
            if auto and (ref == auto or ref in auto or auto in ref):
                fields.append("automation_id")
                score = max(score, 0.85 if ref == auto else 0.7)
            if score > best_score:
                best = el
                best_fields = fields
                best_score = score

        if best is None:
            return None, [], 0.0
        return best, best_fields, min(1.0, best_score)
