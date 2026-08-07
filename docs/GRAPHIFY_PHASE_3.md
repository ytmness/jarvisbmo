# Graphify — Fase 3

## Comando

```bash
graphify extract . --mode deep --code-only
```

## Baseline Fase 2

642 nodos / 1367 edges.

## Resultado Fase 3

**806 nodos / 1617 edges** (56 comunidades).

Delta: **+164 nodos / +250 edges**.

## Nuevos focos

- `packages/ai-contracts`
- `services/jarvis-core/.../ai/*` (orchestrator, adapter_client, models, profiles, sanitize)
- `services/cursor-adapter/src/**` (protocolo v2, engines, mapping, proposeTool, redact, memory store)

## Relaciones esperadas (presentes)

- Pipeline / API → `AiOrchestrator`
- Orchestrator → adapter NDJSON → engines simulated/real
- Proposal path → PolicyEngine / ToolBroker (core authority)

## Relaciones que NO deben existir

Verificación cualitativa tras extract: no hay aristas de implementación desde `@cursor/sdk` hacia:

- Windows automation adapters
- audio hardware capture/speech drivers
- SQLite persistence layer
- PolicyEngine bypass
- tool handler implementations

Las capas locales quedan detrás del custom tool `jarvis.propose_tool` y del orquestador Python.

## Notas

- JSON de workspace templates (permissions/hooks/sandbox) pueden no generar nodos AST — esperado.
- `graphify-out/` permanece gitignored.
