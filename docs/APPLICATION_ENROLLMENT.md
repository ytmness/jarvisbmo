# APPLICATION_ENROLLMENT

Flujo seguro para registrar apps no presentes en `config/windows/apps/`.

```
user teaches app → ApplicationEnrollmentProposal → InstalledApplicationDiscovery
→ candidate → user confirmation → data/windows/apps/<id>.yaml → ExecutableRegistry.register_learned
```

## Reglas

- Discovery solo inspecciona (registro Uninstall / Start Menu); no ejecuta candidatos.
- Cursor/modelo no inventa `executable_path`.
- Manifest mínimo: `supports_uia=false`, sin UIA mutante.
- IDs prohibidos (`powershell`, `cmd`, …) se rechazan.
- Built-in YAML siempre gana en conflicto de `executable_id`.
- Después se usa `app.open` canónico — nunca `spotify.open`.

## Automatización UIA (Fase 12)

Habilitar una acción concreta (“Play”) es un **segundo** flujo: `ApplicationAutomationEnrollmentProposal` + `SelectorStabilityScore` + confirmación → overlay `*.uia.yaml`. Ver [APPLICATION_AUTOMATION_ENROLLMENT.md](APPLICATION_AUTOMATION_ENROLLMENT.md). No convierte la app en `supports_uia=true` global automáticamente.
