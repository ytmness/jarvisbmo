# CONVERSATION_RUNTIME.md — Ciclo de vida conversacional

**Estado:** Normativo (Fase 10 WIP)  
**Código:** `ConversationStateMachine`, `ConversationSession`

## Propósito

Máquina de estados **ortogonal** a `AssistantState` (tools). Gobierna activación, turnos sucesivos, follow-up y reposo real (`DORMANT`) sin mezclar autorización de herramientas.

## Estados

| Estado | Significado |
|--------|-------------|
| `DORMANT` | Reposo; sin Cursor, sin Whisper continuo, sin pipelines Browser/Graphify/memory build/TTS |
| `AWAKE` | Activado (wake o PTT); listo para utterance |
| `LISTENING` | Captura de audio del turno |
| `TRANSCRIBING` | STT local (Whisper) |
| `ROUTING` | `IntentRouter` |
| `THINKING` | Camino Cursor / AI |
| `EXECUTING` | ToolBroker en curso |
| `SPEAKING` | TTS (barge-in keyword permitido) |
| `WAITING_FOLLOWUP` | Espera siguiente turno sin re-wake |
| `SLEEPING` | Transición explícita a reposo |
| `CANCELLED` / `ERROR` | Abort / fallo → recuperación a follow-up o dormant |

Compatibilidad producto: `IDLE` del plano tool se conserva; el UX conversacional usa la tabla anterior. Producto también habla de `CONVERSATION_ACTIVE` como fase agregada ≈ follow-up + turnos (no enum separado obligatorio).

## Transiciones clave

```text
DORMANT → AWAKE|LISTENING   (wake / PTT)
… → ROUTING → EXECUTING|THINKING|SPEAKING|SLEEPING|DORMANT
SPEAKING → WAITING_FOLLOWUP | LISTENING | DORMANT | SLEEPING
WAITING_FOLLOWUP → LISTENING | DORMANT | SLEEPING
SLEEPING → DORMANT
```

Violaciones → `ConversationTransitionError` (salvo `force` para recuperación).

## ConversationSession

| Campo / env | Default | Rol |
|-------------|---------|-----|
| `followup_timeout_seconds` / `JARVIS_CONVERSATION_FOLLOWUP_TIMEOUT_SECONDS` | 45 | Cierra follow-up si no hay actividad |
| `idle_sleep_seconds` / `JARVIS_CONVERSATION_IDLE_SLEEP_SECONDS` | 90 | Idle → sleep/dormant |
| `WakeWordBackend` | PTT | Activación |
| `VoiceSleepMatcher` | — | Frases sueño → `DORMANT` |

Sueño por voz: «gracias Jarvis», «puedes dormir», «eso es todo», «descansa», «cierra conversación», etc.

## DORMANT — requisitos de producto

En `DORMANT` **no** debe haber:

- Llamadas Cursor
- Whisper escuchando de forma continua
- Builds Graphify / sesiones Browser activas por conversación
- Construcción de memoria / TTS en bucle

Wake o push-to-talk es el único camino de salida económico.

## Relación con AssistantState

| Plano | Responsabilidad |
|-------|-----------------|
| Conversation SM | UX de voz / turnos |
| AssistantState | Autorización/ejecución de tools |

Ambos pueden coexistir; el broker sigue siendo la autoridad mutable.

## Referencias

[WAKE / BARGE_IN](BARGE_IN.md), [INTENT_ROUTER.md](INTENT_ROUTER.md), ADR-0098.
