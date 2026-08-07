# Graphify — Fase 5

## Delta

| Métrica | Fase 4 | Fase 5 |
|---------|--------|--------|
| Nodos | 1051 | 1258 |
| Edges | 2231 | 2765 |
| Δ nodos | — | +207 |
| Δ edges | — | +534 |

## Cadenas

- `ToolBroker` → `MemoryService` (vía AppContext)
- `MemoryService` ↔ `MemoryBackend` / `MemoryProposal`
- `AiOrchestrator._compose_prompt` → `MemoryContextBuilder` / `ContextPack`

## Forbidden edges

`cursor-adapter` ↛ ObsidianMarkdownBackend / vault filesystem / MemoryIndex — count 0 in scan.
