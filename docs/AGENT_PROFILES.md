# Perfiles de agente

## general-assistant

- Workspace vacío aislado
- `tools: [mcp]` + denylist amplia (shell/task/edit/read/...)
- Sin red / shell / write
- Store en memoria
- Modelo default: Auto/cost si Router existe; si no, `composer-2.5`

## developer-assistant

- Workspace sembrado desde fixture sandbox
- Lectura permitida (`read/grep/glob/ls/mcp`)
- Write/shell/task denegados
- Modelo default: Auto/balanced si Router existe; fallback `composer-2.5`

Los permisos del perfil nunca los decide el modelo.
