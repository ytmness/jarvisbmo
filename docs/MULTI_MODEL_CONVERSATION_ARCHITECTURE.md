# MULTI_MODEL_CONVERSATION_ARCHITECTURE.md — Arquitectura multi-modelo

**Estado:** Normativo (Stage 2C — Gemini Live voz de producto opt-in; CURRENT = Phase 10)  
**Propietario:** ArchStack LLC  
**Última revisión:** 2026-08-14

---

## 1. Propósito

Definir cómo Jarvis enruta turnos entre tres cerebros sin ceder autoridad a ningún proveedor:

| Capa | Rol | Stage 2A |
|---|---|---|
| **Deterministic** | IntentRouter + fast path / learned / desktop_plan | Producción (texto + PTT fast path) |
| **Realtime conversation** | Protocol `RealtimeConversationBackend` | Texto: CURRENT / Fake / Gemini Live; voz producto Live: `RealtimeVoiceSession` (opt-in `gemini_live`) |
| **Deep reasoning** | Protocol `DeepReasoningBackend` + `DelegatedTask` | Texto: `FakeDeepReasoningBackend` |

Gemini Live **texto** (2A) y **voz de producto** (2C, `RealtimeVoiceSession`) son opt-in. El harness `/v1/diagnostics/live-audio` (2B) sigue siendo diagnóstico, no el runtime principal. Default: `CURRENT` (PTT Phase 10).

---

## 2. Invariantes

1. **AI proposes → Core authorizes → Policy/Broker execute.**  
2. Backends realtime/deep **nunca** reciben `ToolBroker`, Windows, Browser ni filesystem mutable.  
3. Propuestas de herramienta usan `ToolIntentProposal` (provider-neutral), no `ToolProposal` de Cursor.  
4. El **riesgo** lo decide el `ToolRegistry` + PolicyEngine, nunca el backend (`expected_risk` desde `risk_map`, no L1 fijo).  
5. Cursor sigue siendo el proveedor de IA de pago para deep/código. Gemini Live (Stage 2A) es excepción solo como `RealtimeConversationBackend`; **nunca ejecuta tools**.  
6. Default de producción: `ConversationBackendKind.CURRENT`.  
7. Un solo runtime: `ConversationSession` + `ConversationStateMachine` + `MultiModelDispatcher`.  
8. **PTT / `run_turn` no entra al dispatcher.** Voz CURRENT = Phase 10. Voz Gemini = `RealtimeVoiceSession` + API `/v1/conversation/live/*`, no `push_to_talk`.

---

## 3. Dos entradas

```text
VOZ CURRENT (Phase 10)               VOZ LIVE (Stage 2C, opt-in)          TEXTO (Stage 1.5/2A)
POST /v1/conversation/turn           POST /v1/conversation/live/start     POST /v1/conversation/text
  → run_turn / push_to_talk            → RealtimeVoiceSession               → run_text_turn
  → Whisper → IntentRouter             → source → backend → sink            → MultiModelDispatcher
  → SAPI                               → tools: execute_tool_intent
                                       → barge-in local + provider interrupt
```

### Flujo de texto

```text
run_text_turn(text)
  → IntentRouter.route
  → ModelRouter.route_task → TaskRoute
  → DETERMINISTIC: intent_handler (Policy/Broker)
       si handler None → REALTIME (mismo backend CURRENT / fake)
  → REALTIME: build_realtime context → backend events
       (CURRENT | FakeRealtime | GeminiLive si JARVIS_CONVERSATION_BACKEND=gemini_live)
       TOOL_INTENT_PROPOSED → _execute_tool_intent(risk_map[tool_id]) → submit_tool
       send_tool_result vuelve al backend (Gemini: function_response; no ejecuta)
  → DEEP: register DelegatedTask → FakeDeep async → complete_task (sale de active_tasks)
```

Memoria de chat de texto: `ConversationSession.recent_turns` (también DETERMINISTIC).  
PTT sigue usando `AiOrchestrator.session_turns`. No están fusionados.

Journal episódico: append mínimo de metadatos (route/intent/status), **sin** transcript ni PCM. Consolidator no escribe Obsidian.

---

## 4. Contratos (`packages/ai-contracts`)

- `task_routing.py` — `TaskRoute` / `TaskRouteKind` / `TaskComplexity`
- `tool_intent.py` — `ToolIntentProposal`
- `realtime.py` — eventos + `BoundedRealtimeContext` + Protocol
- `delegation.py` — `DelegatedTask` / `DeepTaskResult`
- `deep_reasoning.py` — Protocol + `BoundedDeepContext`
- `persona_profile.py` — proyecciones SOUL / IDENTITY / USER / RESPONSE_STYLE
- `episodic.py` — journal + consolidator (solo proposals)

---

## 5. Contexto particionado

`ConversationContextBuilder`:

- **Realtime:** identity, soul, user, response_style, recent_turns, capabilities_small (± referent / active_task). **Sin** graph, memory_full, full_tool_catalog.
- **Deep:** identity_min + task + flags de packs (`memory`/`graph`/`web`/`visual`) según `TaskRoute.required_context`.

`PersonaProfile` es estable al cambiar `conversation_backend`.

---

## 6. Config

| Env | Valores | Notas |
|---|---|---|
| `JARVIS_CONVERSATION_BACKEND` | `current` (default), `fake_realtime`, `gemini_live` | Texto 2A; voz Live 2C + harness 2B si `gemini_live` |
| `JARVIS_GEMINI_LIVE_MODEL` | id Live | Default documentado en código; no clavar un id eterno |
| `GEMINI_API_KEY` | secreto | Solo env; nunca git/SQLite/prompts |
| `JARVIS_LIVE_AUDIO_TIMEOUT_S` | segundos | Timeout del bridge (default 30) |

---

## 7. Routing texto vs voz nativa

```text
text input:
  can route DETERMINISTIC before provider

native realtime voice:
  provider may propose tool intent
  Core still authorizes execution
```

`"pon el volumen al 30"` en texto sigue DETERMINISTIC. En Live audio-to-audio puede llegar como functionCall.

## 8. Fuera de Stage 2C (Stage 2D+)

- Reconnect rico, GoAway, session resumption, métricas persistidas
- Deep Cursor productivo (`AiOrchestratorDeepAdapter`)
- Fusionar `session_turns` (PTT) con `recent_turns` (texto)
- Unificar `/conversation/turn` con Live
- AEC / device hot-swap
- Consolidación durable a Obsidian

Ver ADR-0151–0155.
