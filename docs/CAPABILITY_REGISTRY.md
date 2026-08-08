# CAPABILITY_REGISTRY.md — Registro y taxonomía de capacidades

**Estado:** Normativo (Fase 10)  
**Código:** `CapabilityRegistry`, `CapabilityStatus`, `jarvis-diag capability-matrix`

## Propósito

Fuente de verdad **runtime** de qué tools están registradas, implementadas, habilitadas y con qué backend (`real` / `fake` / `simulated` / `n/a`). Alimenta el prompt hacia Cursor (`ToolCapabilityContextBuilder`) y el diagnóstico claro al usuario.

## ImplementationStatus

| Valor | Significado |
|-------|-------------|
| `IMPLEMENTED` | Handler en broker + usable |
| `REGISTERED_NOT_IMPLEMENTED` | En catálogo documental / stub sin handler |
| `DEFERRED` | Explícitamente pospuesto (F0 file/task) |
| `DISABLED` | Apagado por config |

## CapabilityStatus (usuario / matrix)

| Estado | Significado |
|--------|-------------|
| `SUPPORTED` | Registrada, implementada, usable bajo política |
| `NOT_IMPLEMENTED` | Sin implementación usable |
| `REGISTERED_NOT_IMPLEMENTED` | Registrada en docs, no en broker |
| `DEFERRED` | Diferida conscientemente |
| `POLICY_DENIED` | Denegada por Policy / manifests |
| `APP_NOT_REGISTERED` | App fuera del registry Windows |
| `ACTION_REQUIRES_CONFIRMATION` | L2+ pendiente |
| `BACKEND_UNAVAILABLE` | Plano fake/offline/roto |
| `MODEL_CAPABILITY_UNKNOWN` | p. ej. visión por modelo |
| `NETWORK_UNAVAILABLE` / `AUTHENTICATION_REQUIRED` / `DISABLED` | Otros gates |

Distinción crítica F10-08: **`NOT_IMPLEMENTED` ≠ `POLICY_DENIED`**.

## Tools diferidas Phase 10

| tool_id | Nota |
|---------|------|
| `file.search` | Catálogo F0; usar `obsidian.search` para vault |
| `file.open` | Sin handler broker |
| `task.run_registered` | SafeCommandRunner es Developer Mode, no tool conversacional |

## ToolCapabilityContext

Lista acotada de tools **implementadas** hacia Cursor (`jarvis.propose_tool`). Omite diagnostics.* y developer.* en perfil general. Risk level **no** se expone manipulable al modelo.

## Fake backends warning

Si algún plano (`browser`, `graph`, `memory`, `windows`, `audio`, `vision`, `cursor`) está en `fake`/`simulated`:

```text
INTERACTIVE_RUNTIME_HAS_FAKE_BACKENDS
```

## CLI

```powershell
jarvis-diag capability-matrix
```

## Referencias

[TOOL_CATALOG.md](TOOL_CATALOG.md), [INTERACTIVE_RUNTIME.md](INTERACTIVE_RUNTIME.md), ADR-0101 / ADR-0109 / ADR-0110.
