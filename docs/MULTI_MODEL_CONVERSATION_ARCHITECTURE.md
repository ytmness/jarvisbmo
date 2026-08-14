# MULTI_MODEL_CONVERSATION_ARCHITECTURE.md — Arquitectura multi-modelo

**Estado:** Normativo (Stage 2B — Gemini Live texto + transporte PCM de diagnóstico; voz producto = Phase 10)  
**Propietario:** ArchStack LLC  
**Última revisión:** 2026-08-14

---

## 1. Propósito

Definir cómo Jarvis enruta turnos entre tres cerebros sin ceder autoridad a ningún proveedor:

| Capa | Rol | Stage 2A |
|---|---|---|
| **Deterministic** | IntentRouter + fast path / learned / desktop_plan | Producción (texto + PTT fast path) |
| **Realtime conversation** | Protocol `RealtimeConversationBackend` | Texto: `CurrentTextSpeechBackend` (default), `FakeRealtime`, o `GeminiRealtimeConversationBackend` (opt-in); voz PTT no usa este protocol |
| **Deep reasoning** | Protocol `DeepReasoningBackend` + `DelegatedTask` | Texto: `FakeDeepReasoningBackend` |

Gemini Live **texto** está implementado como backend opt-in. Transporte PCM existe vía `RealtimeAudioBridge` + harness `/v1/diagnostics/live-audio` (no es voz de producto). Default sigue `CURRENT`. Integración PTT = Stage 2C.

---

## 2. Invariantes

1. **AI proposes → Core authorizes → Policy/Broker execute.**  
2. Backends realtime/deep **nunca** reciben `ToolBroker`, Windows, Browser ni filesystem mutable.  
3. Propuestas de herramienta usan `ToolIntentProposal` (provider-neutral), no `ToolProposal` de Cursor.  
4. El **riesgo** lo decide el `ToolRegistry` + PolicyEngine, nunca el backend (`expected_risk` desde `risk_map`, no L1 fijo).  
5. Cursor sigue siendo el proveedor de IA de pago para deep/código. Gemini Live (Stage 2A) es excepción solo como `RealtimeConversationBackend`; **nunca ejecuta tools**.  
6. Default de producción: `ConversationBackendKind.CURRENT`.  
7. Un solo runtime: `ConversationSession` + `ConversationStateMachine` + `MultiModelDispatcher`.  
8. **PTT / `run_turn` no entra al dispatcher** hasta un Stage 2 explícito. Voz = Phase 10 (`AudioPipeline.push_to_talk` → `intent_handler` / `ai_ask`).

---

## 3. Dos entradas

```text
VOZ (producto Phase 10)              TEXTO (producto Stage 1.5)
ConversationSession.run_turn         jarvis-interactive --text
POST /v1/conversation/turn           POST /v1/conversation/text
  → audio.push_to_talk()               → ConversationSession.run_text_turn
  → intent_handler | ai_ask              → MultiModelDispatcher.handle_text_turn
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
| `JARVIS_CONVERSATION_BACKEND` | `current` (default), `fake_realtime`, `gemini_live` | `gemini_live` honrado. Texto = 2A; PCM = harness 2B. |
| `JARVIS_GEMINI_LIVE_MODEL` | id Live | Default documentado en código; no clavar un id eterno |
| `GEMINI_API_KEY` | secreto | Solo env; nunca git/SQLite/prompts |
| `JARVIS_LIVE_AUDIO_TIMEOUT_S` | segundos | Timeout del bridge (default 30) |

---

## 7. Fuera de Stage 2B

- Meter PTT / `run_turn` en el dispatcher (Stage 2C)
- Gemini como frontend de voz de producto (Stage 2C)
- Captura de mic vía `AudioPipeline` hacia Live
- Reconnect rico, session recovery, métricas persistidas (Stage 2D)
- Deep Cursor productivo (`AiOrchestratorDeepAdapter`)
- Fusionar `session_turns` (PTT) con `recent_turns` (texto)
- Consolidación durable a Obsidian

`"pon el volumen al 30"` sigue DETERMINISTIC.

Ver ADR-0151, ADR-0152, ADR-0153, ADR-0154.
