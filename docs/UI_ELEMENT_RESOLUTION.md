# UI_ELEMENT_RESOLUTION

`UIElementResolver` estados: `RESOLVED | AMBIGUOUS | NOT_FOUND | STALE | UNSUPPORTED`.

Prioridad de matching: `automation_id` > `control_type` > `name` > ancestry. Sin first-match silencioso.

`revalidate(element)` re-resuelve por selector y compara `runtime_identity`. Cambio → `STALE` / `UIA_TARGET_CHANGED`.

Correlación visual (`GroundedVisualElement`) es ayuda — nunca decide sola.
