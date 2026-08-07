# EVENT_MODEL.md

## Sobre común

Campos: `envelope_version`, `event_type`, `event_id`, `session_id`, `correlation_id`, `causation_id`, `occurred_at`, `source`, `payload`.

`source ∈ {core, policy, broker, state_machine, adapter, api, persistence, cli}`

## Bus

`InMemoryEventBus` publica a handlers sync/async y guarda historial en memoria. Además, el core persiste una copia redactada en `audit_events` con cadena de hashes.

## Eventos relevantes Fase 1

| Tipo | Cuándo |
|---|---|
| `state.transitioned` | Transición válida |
| `state.transition_rejected` | Transición inválida |
| `tool.request_received` | Entrada al broker |
| `policy.decided` | Tras evaluar política |
| `confirmation.created` / `accepted` | Flujo L2 |
| `tool.started` / `completed` / `failed` / `timeout` / `cancelled` | Ejecución |
| `tool.result` | Resultado tipado final |
| `action.cancelled` | Cancelación vía API |
| `audit.tool_result` | Persistencia |

Los payloads de auditoría se pasan por `redact()` antes de escribirse.
