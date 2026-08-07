# Fase 3 — Implementación (Cursor SDK)

## Alcance

Integración real y controlada de `@cursor/sdk@1.0.27` (runtime **local**) para razonamiento, streaming, cancelación, selección de modelo y propuestas de herramientas vía frontera `ToolProposal`. Audio local permanece local.

Fuera de alcance: Windows automation, Obsidian, Graphify runtime, browser, visión, wake word, cloud agents, subagents, shell arbitrario.

## Piezas

| Pieza | Ubicación |
|-------|-----------|
| Contratos AI | `packages/ai-contracts` |
| Adapter NDJSON v2 | `services/cursor-adapter` |
| Orquestador | `services/jarvis-core/src/jarvis_core/ai/` |
| Workspaces | `services/cursor-adapter/workspace-templates/` → `data/runtime/workspaces/` |
| Migración | `0003_provider_executions.sql` |

## Configuración

```text
JARVIS_CURSOR_MODE=simulated|real
CURSOR_API_KEY=crsr_...   # solo env; nunca SQLite/logs
JARVIS_AI_PROFILE=general-assistant|developer-assistant
```

Sin API key: `cursor.status` degradado / unavailable; audio y diagnóstico siguen.

## Frontera de autoridad

Cursor propone. Jarvis valida, autoriza y ejecuta solo tools registradas (`system.get_status`, `audio.stop`, `diagnostics.*` en non-prod).

## Graphify

Ver `docs/GRAPHIFY_PHASE_3.md`.
