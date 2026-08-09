# APPLICATION_AUTOMATION_ENROLLMENT

Distinto del app enrollment F11 (`supports_uia=false`).

Flujo F12:

1. App ya registrada
2. Usuario pide enseñar acción concreta ("aprende a pulsar Play")
3. Inspect/find → candidato + `SelectorStabilityScore`
4. Confirmación explícita (`LOCAL_USER_EXPLICIT`)
5. Extiende overlay YAML en `data/windows/apps/{id}.uia.yaml` con ese control/acción

Frágiles → `SELECTOR_UNSTABLE` (doble confirmación). Cursor no puede ampliar manifests solo.
