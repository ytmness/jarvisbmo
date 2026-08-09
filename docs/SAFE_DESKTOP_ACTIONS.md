# SAFE_DESKTOP_ACTIONS

Principio: **UIA es la autoridad de mutación**. Toda acción `ui.invoke|set_value|select|toggle` pasa por:

1. Revalidación de ventana
2. `DialogGuard` pre
3. `UIElementResolver.resolve` / `revalidate`
4. Guard sensible (`SENSITIVE_INPUT_DENIED`)
5. Policy + Broker (ya aplicados en `submit_tool`)
6. Backend UIA pattern (Invoke/Value/Selection/Toggle) — nunca click_input
7. `ActionVerifier` con postconditions / read-back
8. `DialogGuard` post → `UNEXPECTED_DIALOG` detiene planes

Errores clave: `UI_ELEMENT_STALE`, `UIA_TARGET_CHANGED`, `SENSITIVE_INPUT_DENIED`, `UNEXPECTED_DIALOG`, `DESKTOP_PLAN_TOO_COMPLEX`, `AMBIGUOUS_DESKTOP_REFERENCE`, `SELECTOR_UNSTABLE`.
