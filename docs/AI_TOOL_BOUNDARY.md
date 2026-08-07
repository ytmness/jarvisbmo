# Frontera de herramientas AI

Cursor solo ve `jarvis.propose_tool`.

```text
propose_tool -> ToolProposal -> schema -> PolicyEngine -> ToolBroker -> tool
Resultado sanitizado -> adapter -> agente
```

El modelo **no** puede fijar `risk_level`, `confirmation_required` ni permissions.

Límites: `max_tool_calls_per_run=5`, idempotencia por `(requestId, runId, tool_id, argument_hash)`, deny de tools no registradas (p. ej. `powershell.run`).
