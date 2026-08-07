# Confirmaciones por voz (diagnóstico)

## Scope

Solo `diagnostics.require_confirmation` en entorno development/test.

## TTL por canal

| Canal  | TTL |
|--------|-----|
| voice  | 30 s |
| visual | 60 s |

## Gramática determinista (tras normalización)

Aceptar: `confirmar`, `sí confirmar`, `si confirmar`, `confirma`  
Rechazar: `cancelar`, `no cancelar`, `rechazar`

Distinta del challenge visual de `docs/PERMISSIONS.md` §7.3 (`confirmo <tool>`).

Sin coincidencia exacta → re-pregunta (`reprompt: true`). No hay LLM en la decisión.

Ligada a `argument_hash`, un solo uso, una sola acción pendiente.
