# Fase 10 — Implementación Integration / Conversational UX

**Fecha:** 2026-08-08  
**Estado:** Cerrada (pass parcial — ver PHASE_10_CLOSE_REPORT.md)

## Resumen

Jarvis cierra la brecha entre planos ya implementados y la experiencia de asistente personal: **Conversation Runtime**, routing determinista antes del LLM, catálogo vivo hacia Cursor, persona/estilo de respuesta, TTS por oraciones cancelable, barge-in por intención de interrupción, y taxonomía de capacidades. No amplía autonomía visual ni relaja Policy/Broker.

## Entry gate

| Doc | Contenido |
|-----|-----------|
| [PHASE_10_ENTRY_GATE.md](PHASE_10_ENTRY_GATE.md) | Precondiciones, fronteras, riesgos diferidos |
| [CONVERSATIONAL_UX.md](CONVERSATIONAL_UX.md) | Requisitos de producto |
| [CONVERSATIONAL_UX_TESTING.md](CONVERSATIONAL_UX_TESTING.md) | Guion humano integrado |

## Entregables

| Área | Estado | Ubicación principal |
|------|--------|---------------------|
| Conversation state machine | WIP / presente | `packages/state-machine/.../conversation.py` |
| `ConversationSession` | WIP / presente | `services/audio-engine/.../conversation.py` |
| Wake backends | Presente | `services/audio-engine/.../wakeword/` |
| `IntentRouter` + fast path | Presente | `jarvis_core/ai/intent_router.py` + `app.py` |
| Persona / response style | Presente | `jarvis_ai_contracts/persona.py`, `response_style.py`, `config/persona/` |
| Model routing | Presente | `jarvis_core/ai/model_router.py` (`conversation-fast`) |
| Capability registry / matrix | Presente | `diagnostics/capability_registry.py`, `capability_matrix.py` |
| Tool catalog → prompt | Presente | `ToolCapabilityContextBuilder`, `capability_manifest` |
| TTS queue / sentence chunking | Presente | `tts_queue.py`, `speech_formatter.py` |
| LatencyTrace | Presente | `jarvis_audio_contracts/latency.py` |
| Barge-in keyword | Presente | ADR-0095 + `AudioPipeline` stop matcher |
| Interactive runtime warning | Presente | `INTERACTIVE_RUNTIME_HAS_FAKE_BACKENDS` |
| Docs de fase | En curso | este árbol `PHASE_10_*` / planos UX |
| Marker `conversational_real` | Intended | pytest / guion; Cursor real diferido |

## Flujo canónico

```text
Wake/PTT → AWAKE → capture → Whisper (turno)
  → IntentRouter
      ├─ sleep/stop → local (sin Cursor)
      ├─ fast_path  → ToolRequest → PolicyEngine → ToolBroker → ack TTS
      └─ cursor     → ModelRouter → AiOrchestrator (+ selective context)
                        → ToolProposal → Policy → Broker
  → ResponseStylePolicy → SpeechFormatter → TtsQueue → SAPI
  → WAITING_FOLLOWUP → (timeout/idle) → DORMANT
```

## Perfil y markers

| Ítem | Valor |
|------|--------|
| Perfil voz rápida | `conversation-fast` (`optimize_for=speed`) |
| Marker offline / integrado | `conversational_real` (intended) |
| Marker Cursor real | `conversation_cursor_real` — **deferred** hasta rotación de credencial |
| Arranque integrado | `scripts/run-integrated.ps1` |
| Timeouts | `JARVIS_CONVERSATION_FOLLOWUP_TIMEOUT_SECONDS` (default 45), `JARVIS_CONVERSATION_IDLE_SLEEP_SECONDS` (default 90) |

## Tools diferidas (catálogo F0)

`file.search`, `file.open`, `task.run_registered` → `DEFERRED` / `REGISTERED_NOT_IMPLEMENTED` en capability-matrix; sin handler en broker conversacional.

## Fronteras sin cambio

- Graphify / Browser aislados; Vision read-only; sin coordenadas / teclado arbitrario.
- Identidad: no afirmar “no puedo controlar Windows” si existen tools Windows registradas; explicar cause concreta (`POLICY_DENIED`, `APP_NOT_REGISTERED`, etc.).

## Docs de dominio

| Doc | Tema |
|-----|------|
| [CONVERSATION_RUNTIME.md](CONVERSATION_RUNTIME.md) | Estados y sesión |
| [INTENT_ROUTER.md](INTENT_ROUTER.md) | Clasificación |
| [FAST_PATH.md](FAST_PATH.md) | Camino sin Cursor |
| [JARVIS_PERSONA.md](JARVIS_PERSONA.md) | Identidad |
| [RESPONSE_STYLE_POLICY.md](RESPONSE_STYLE_POLICY.md) | Verbosity |
| [TTS_STREAMING.md](TTS_STREAMING.md) | Chunking SAPI |
| [BARGE_IN.md](BARGE_IN.md) | Interrupción |
| [VOICE_LATENCY.md](VOICE_LATENCY.md) | Métricas |
| [CAPABILITY_REGISTRY.md](CAPABILITY_REGISTRY.md) | Taxonomía |
| [INTERACTIVE_RUNTIME.md](INTERACTIVE_RUNTIME.md) | Sesión integrada |
| [PHASE_10_TESTING.md](PHASE_10_TESTING.md) | Suites |
| [THREAT_MODEL_PHASE_10.md](THREAT_MODEL_PHASE_10.md) | Amenazas |
| [PHASE_10_CLOSE_REPORT.md](PHASE_10_CLOSE_REPORT.md) | Cierre (TBD) |
