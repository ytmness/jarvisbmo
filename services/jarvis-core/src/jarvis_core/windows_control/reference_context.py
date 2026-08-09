"""Short-TTL desktop pronoun / reference context (never persisted)."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class DesktopReferenceContext:
    ttl_s: float = 45.0
    active_window_id: str | None = None
    active_application_id: str | None = None
    recent_elements: list[dict[str, Any]] = field(default_factory=list)
    recent_grounded: list[dict[str, Any]] = field(default_factory=list)
    last_resolved: dict[str, Any] | None = None
    last_calc_result: str | None = None
    last_calc_expression: str | None = None
    updated_at: float = field(default_factory=time.monotonic)

    def touch(self) -> None:
        self.updated_at = time.monotonic()

    def expired(self) -> bool:
        return (time.monotonic() - self.updated_at) > self.ttl_s

    def clear_if_expired(self) -> None:
        if self.expired():
            self.active_window_id = None
            self.active_application_id = None
            self.recent_elements.clear()
            self.recent_grounded.clear()
            self.last_resolved = None
            self.last_calc_result = None
            self.last_calc_expression = None

    def remember_window(self, window_id: str, application_id: str | None = None) -> None:
        self.clear_if_expired()
        self.active_window_id = window_id
        if application_id:
            self.active_application_id = application_id
        self.touch()

    def remember_calc_result(self, result: str, expression: str | None = None) -> None:
        self.clear_if_expired()
        self.last_calc_result = result
        self.last_calc_expression = expression
        self.touch()

    def remember_elements(self, elements: list[dict[str, Any]]) -> None:
        self.clear_if_expired()
        self.recent_elements = elements[:20]
        self.touch()

    def remember_grounded(self, grounded: list[dict[str, Any]]) -> None:
        self.clear_if_expired()
        self.recent_grounded = grounded[:12]
        self.touch()

    def remember_resolved(self, element: dict[str, Any]) -> None:
        self.clear_if_expired()
        self.last_resolved = element
        self.touch()

    def resolve_pronoun(self) -> dict[str, Any] | None:
        """Return single high-confidence referent or None if ambiguous/missing."""
        self.clear_if_expired()
        if self.last_resolved is not None:
            return {"kind": "last_resolved", "element": self.last_resolved, "confidence": 0.95}
        high = [g for g in self.recent_grounded if float(g.get("correlation_confidence") or 0) >= 0.85 and g.get("grounded")]
        if len(high) == 1:
            return {"kind": "grounded", "element": high[0].get("element_ref"), "confidence": high[0].get("correlation_confidence")}
        if len(self.recent_elements) == 1:
            return {"kind": "inspected", "element": self.recent_elements[0], "confidence": 0.8}
        return None
