# EVENT_MODEL.md

## Sobre común

Campos: `envelope_version`, `event_type`, `event_id`, `session_id`, `correlation_id`, `causation_id`, `occurred_at`, `source`, `payload`.

`source ∈ {core, policy, broker, state_machine, adapter, api, persistence, cli}`

## Bus

`InMemoryEventBus` publica a handlers sync/async y guarda historial en memoria. El core persiste **solo** eventos allowlisted en `audit_events` (ADR-0009).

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

## Eventos de audio Fase 2 (metadatos; sin texto/PCM)

`audio.device.*`, `audio.capture.*`, `audio.buffer.overflow`, `audio.speech.*`, `audio.utterance.created`, `audio.transcription.*` (chars/RTF/error, no transcript), `audio.tts.*` (chars/voice, no texto), `audio.model.*`

Los payloads de auditoría se pasan por `sanitize_for_audit()` / `redact()` antes de escribirse.
