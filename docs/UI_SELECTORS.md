# UI_SELECTORS

Selectores persistidos (skills / enrollment) son **declarativos**:

```json
{
  "application_id": "calculator",
  "selector": {"automation_id": "clearButton", "control_type": "Button"},
  "control_semantic_id": "clear"
}
```

Prohibido persistir: `window_id`, `hwnd`, `runtime_identity`, coordenadas, `keys`/`type_keys`.

`SelectorStabilityScore`: estable si hay `automation_id` + `control_type` y score ≥ 0.7.
