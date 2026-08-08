from __future__ import annotations

from jarvis_vision_contracts.models import (
    VisualContextPack,
    VisualObservation,
    VisualObservationItem,
    utc_now,
)


class FakeVisionProvider:
    """Deterministic vision provider for offline tests — no action fields."""

    async def analyze(
        self,
        pack: VisualContextPack,
        *,
        prompt: str,
        model_id: str | None = None,
    ) -> VisualObservation:
        title = pack.window_ref.get("title_sanitized") or "window"
        proc = pack.window_ref.get("process_name") or "process"
        summary = (
            f"Canned visual observation for '{title}' ({proc}). "
            f"Prompt: {(prompt or '')[:120]}"
        )
        observations: list[VisualObservationItem] = []
        for el in pack.relevant_elements[:5]:
            label = el.name or el.automation_id or el.control_type or el.element_id
            observations.append(
                VisualObservationItem(
                    text=f"Visible element: {label}",
                    confidence=0.5,
                    referenced_name=el.name or el.automation_id,
                )
            )
        referenced = [
            str(x)
            for x in (
                [el.name for el in pack.relevant_elements if el.name]
                + [el.automation_id for el in pack.relevant_elements if el.automation_id]
            )
            if x
        ][:8]
        return VisualObservation(
            summary=summary,
            observations=observations,
            uncertainty="fake provider — not model output",
            referenced_elements=referenced,
            target_identity={
                "window_id": pack.window_ref.get("window_id"),
                "application_id": pack.application_id,
            },
            capture_timestamp=pack.captured_at,
            created_at=utc_now(),
        )
