# Graphify — Fase 6

## Delta (developer global graph 0.9.20)

| Métrica | Fase 5 | Fase 6 |
|---------|--------|--------|
| Nodos | 1258 | 1466 |
| Edges | 2765 | 3357 |
| Δ nodos | — | +208 |
| Δ edges | — | +592 |

Runtime pin (aislado, no global): **graphifyy==0.9.34**.

## Cadenas

- `AiOrchestrator` → `GraphContextBuilder` ← `CodeGraphService`
- `CodeGraphService` ← `AppContext` → `GraphifyBackend`
- `graphify.query` → ToolBroker / PolicyEngine (L0)

## Forbidden edges

| Relación | Count |
|----------|-------|
| cursor-adapter → GraphifyBackend / jarvis_graphify | 0 |
| jarvis_graphify → ObsidianMarkdownBackend / jarvis_obsidian | 0 |

## Privacy

- code-only
- no semantic backend
- no MCP a Cursor
- query log disable forzado
- artifacts fuera de Git
- global Graphify intacto (0.9.20)
