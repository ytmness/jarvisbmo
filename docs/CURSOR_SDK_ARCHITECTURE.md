# Arquitectura Cursor SDK

```mermaid
flowchart TD
  Core[jarvis-core] -->|NDJSON v2 stdio| Adapter[cursor-adapter]
  Adapter -->|Agent.create local| SDK["@cursor/sdk"]
  SDK --> Model[Cursor model]
  Model -->|stream events| Adapter
  Adapter -->|ProviderEvent| Core
  Core --> Policy[PolicyEngine]
  Policy --> Broker[ToolBroker]
  Broker -->|sanitized ToolResult| Adapter
```

## Hechos del SDK 1.0.27

- Runtime: `local: { cwd, sandboxOptions, autoReview, customTools, store, settingSources, enableAgentRetries }`
- Modelos: `Cursor.models.list()`
- Router: `auto-smart` + `optimize_for` (Teams/Enterprise; detectado en runtime)
- Custom tool: `jarvis.propose_tool` (no ejecuta Windows)
- Cancel: `run.cancel()` si `run.supports("cancel")`
- Store: memory store custom para general-assistant; no JSONL en git

## Defensa en profundidad

1. Workspace aislado
2. `tools` / `disallowedTools` (incluye deny `task`)
3. `sandboxOptions` (con degradación documentada en Windows si falla)
4. `autoReview` + `permissions.json`
5. Hooks file-based deny shell
6. Adapter redact
7. PolicyEngine + ToolBroker
