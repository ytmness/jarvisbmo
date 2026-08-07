# GRAPHIFY_PHASE_1.md

Validación estructural al cierre de Fase 1.

## Comando

```powershell
graphify extract . --mode deep --code-only
# o
.\scripts\graphify.ps1
```

## Resultado

- Artefacto: `graphify-out/graph.json` (gitignored)
- Escala: 382 nodos, 802 edges, 28 communities
- Graphify **no** forma parte del runtime

## Símbolos verificados (`graphify query`)

| Consulta | Detectado |
|---|---|
| ToolBroker | Sí |
| PolicyEngine | Sí |
| StateMachine | Sí |
| ToolRequest / contracts | Sí |
| AppContext (core) | Sí |
| Database (persistencia) | Sí |
| create_app() (API) | Sí |
| SimulatedCursorAdapterClient | Sí |

## Limitaciones

- Fixtures JSON no generan nodos AST.
- Migraciones `.sql` requieren opcional `tree_sitter_sql` para aportar nodos.
- El proceso TypeScript del adapter se acopla débilmente comparado con el cliente Python.
- Warnings de archivos “zero nodes” en fixtures son esperables en `--code-only`.
