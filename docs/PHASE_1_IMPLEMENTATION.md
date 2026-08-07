# PHASE_1_IMPLEMENTATION.md

**Estado:** Implementado  
**Fecha:** 2026-08-06

## Objetivo cumplido

Base local ejecutable de Jarvis sin automatización real de Windows, audio real, Obsidian, navegador, visión ni Cursor SDK real.

## Componentes entregados

| Componente | Ubicación |
|---|---|
| Contratos Pydantic + JSON Schema + zod | `packages/contracts` |
| Event bus | `packages/event-models` |
| Máquina de estados (9 estados) | `packages/state-machine` |
| Motor de políticas L0–L3 + confirmaciones | `packages/policy-engine` |
| Broker + tools diagnósticas | `packages/tool-sdk` |
| Core API + SQLite + logs | `services/jarvis-core` |
| Adaptador Cursor simulado (NDJSON/stdio) | `services/cursor-adapter` |
| CLI diagnóstico | `apps/diagnostics-cli` |
| Stubs de integración | `integrations/*` |

## Herramientas registradas (Fase 1)

- `system.get_status` (L0)
- `audio.stop` (L1)
- `diagnostics.echo` (L0, dev-only)
- `diagnostics.wait` (L0, dev-only)
- `diagnostics.fail` (L0, dev-only)
- `diagnostics.require_confirmation` (L2, dev-only)

## Cómo verificar

```powershell
.\scripts\bootstrap.ps1
.\scripts\test.ps1
.\scripts\dev.ps1   # en otra terminal: jarvis-diag health / session-new / request ...
```

## No incluido (intencional)

Windows real, Obsidian real, Graphify runtime, Cursor SDK, voz, visión, shell libre, bind no-loopback.

## Graphify (post-implementación)

Comando: `graphify extract . --mode deep --code-only`

Resultado: `graphify-out/graph.json` — **382 nodos, 802 edges** (gitignored).

Detectado vía `graphify query`: `ToolBroker`, `PolicyEngine`, `StateMachine`, `ToolRequest`, `AppContext`, `Database`, `create_app()`, `SimulatedCursorAdapterClient`.

Limitaciones observadas:

- Fixtures JSON y `.sql` no aportan nodos (AST code-only; SQL requiere `tree_sitter_sql` opcional).
- El proceso TypeScript del adapter aparece más débilmente acoplado que el cliente Python `SimulatedCursorAdapterClient`.
- Graphify **no** es dependencia de runtime ni del arranque.

Ver `scripts/graphify.ps1`.
