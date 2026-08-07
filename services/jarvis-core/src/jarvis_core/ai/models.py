from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from jarvis_ai_contracts.models import ModelCatalogEntry, ModelSelection, ModelSelectionMode, OptimizeFor


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class ModelCatalog:
    ttl_seconds: int = 300
    entries: list[ModelCatalogEntry] = field(default_factory=list)
    router_available: bool = False
    fetched_at: datetime | None = None

    def is_fresh(self) -> bool:
        if not self.fetched_at:
            return False
        age = (utc_now() - self.fetched_at).total_seconds()
        return age < self.ttl_seconds

    def update(self, payload: dict[str, Any]) -> None:
        self.entries = [
            ModelCatalogEntry(
                model_id=m["model_id"],
                display_name=m.get("display_name", m["model_id"]),
                available=bool(m.get("available", True)),
                parameters=list(m.get("parameters") or []),
                variants=list(m.get("variants") or []),
                aliases=list(m.get("aliases") or []),
            )
            for m in payload.get("models", [])
        ]
        self.router_available = bool(payload.get("router_available"))
        self.fetched_at = utc_now()

    def resolve(self, requested: ModelSelection) -> ModelSelection:
        """Resolve requested selection against catalog; never invent router."""
        if requested.mode == ModelSelectionMode.AUTO:
            if self.router_available and any(e.model_id == "auto-smart" for e in self.entries):
                return ModelSelection(
                    mode=ModelSelectionMode.AUTO,
                    model_id="auto-smart",
                    optimize_for=requested.optimize_for or OptimizeFor.COST,
                )
            # Fallback manual
            fallback = requested.model_id or "composer-2.5"
            if self.entries and not any(e.model_id == fallback for e in self.entries):
                fallback = self.entries[0].model_id
            return ModelSelection(mode=ModelSelectionMode.MANUAL, model_id=fallback)
        # manual
        mid = requested.model_id
        if self.entries and not any(e.model_id == mid for e in self.entries):
            # keep requested but mark via same object; orchestrator may deny
            pass
        return requested

    def to_public(self) -> dict[str, Any]:
        return {
            "router_available": self.router_available,
            "fetched_at": self.fetched_at.isoformat() if self.fetched_at else None,
            "models": [e.model_dump(mode="json") for e in self.entries],
        }
