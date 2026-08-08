# Visual Grounding

Date: 2026-08-08

## Purpose

`VisualGroundingService` correlates model **visual observations** with **UIA element references** so future actions (via separate tools) can target the correct control — without performing any action during grounding.

**Grounding ≠ click.** F9 never invokes `ui.invoke`, sends coordinates, or simulates input from the vision path (ADR-0082, ADR-0089).

## GroundedVisualElement

Definition: `jarvis_vision_contracts.models.GroundedVisualElement`

| Field | Description |
|-------|-------------|
| `grounding_id` | `gve_*` unique id |
| `observation_ref` | Text snippet from model observation |
| `element_ref` | Matched `UIElementRef` or `null` |
| `correlation_confidence` | 0.0–1.0 fuzzy match score |
| `matching_fields` | e.g. `["name"]`, `["automation_id"]` |
| `target_window` | `window_id` (not hwnd) |
| `grounded` | `true` when match accepted |
| `resolved_at` | UTC timestamp |

## Matching logic

`jarvis_core/vision/grounding.py`:

1. Normalize observation text and UIA `name` / `automation_id`.
2. Fuzzy match against `relevant_elements` from the same inspect.
3. **Skip** sensitive elements (same rules as capture policy redaction).
4. Emit `GroundedVisualElement` per observation item — read-only.

No ranking into click targets; no bounding boxes or screen coordinates exported.

## Invocation

Triggered when `vision.inspect` runs with `run_grounding=true` (default) **after** optional `VisionProvider.analyze()` (`run_analysis`).

Flow:

```text
capture → VisualContextPack → [analyze → VisualObservation] → ground → GroundedVisualElement[]
```

If analysis skipped, grounding may still run on UIA-only context where observations exist.

## Future actions

A grounded element is **evidence** for a human or planner — not an automatic action permit. Any click/type must go through:

- `ui.find` / `ui.inspect` (L0)
- `ui.invoke` / `ui.set_value` / … (manifest-governed L1–L2)

with separate TOCTOU revalidation at action time.

## Tests

- `tests/integration/test_phase9_vision.py::test_grounding_without_ui_invoke`
- `tests/integration/test_phase9_vision_e2e.py` — no PowerShell side effects

## Related

[VISION_ARCHITECTURE.md](VISION_ARCHITECTURE.md), [WINDOWS_AUTOMATION_ARCHITECTURE.md](WINDOWS_AUTOMATION_ARCHITECTURE.md), ADR-0082, ADR-0089.
