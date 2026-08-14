# MULTI_MODEL_CONVERSATION_ARCHITECTURE.md — Arquitectura multi-modelo

**Estado:** Normativo (Stage 1.5 — texto producto vía dispatcher; voz = Phase 10)  
**Propietario:** ArchStack LLC  
**Última revisión:** 2026-08-14

---

## 1. Propósito

Definir cómo Jarvis enruta turnos entre tres cerebros sin ceder autoridad a ningún proveedor:

| Capa | Rol | Stage 1.5 |
|---|---|---|
| **Deterministic** | IntentRouter + fast path / learned / desktop_plan | Producción (texto + PTT fast path) |
| **Realtime conversation** | Protocol `RealtimeConversationBackend` | Texto: `CurrentTextSpeechBackend` (default) o `FakeRealtime`; voz PTT no usa este protocol |
| **Deep reasoning** | Protocol `DeepReasoningBackend` + `DelegatedTask` | Texto: `FakeDeepReasoningBackend` |

Gemini Live **no** está implementado. `JARVIS_CONVERSATION_BACKEND=gemini_live` cae a `current`.

---

## 2. Invariantes

1. **AI proposes → Core authorizes → Policy/Broker execute.**  
2. Backends realtime/deep **nunca** reciben `ToolBroker`, Windows, Browser ni filesystem mutable.  
3. Propuestas de herramienta usan `ToolIntentProposal` (provider-neutral), no `ToolProposal` de Cursor.  
4. El **riesgo** lo decide el `ToolRegistry` + PolicyEngine, nunca el backend (`expected_risk` desde `risk_map`, no L1 fijo).  
5. Cursor sigue siendo el único proveedor de IA de pago autorizado para deep/producción; Gemini Live (Stage 2) es excepción solo-voz documentada aparte.  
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
       TOOL_INTENT_PROPOSED → _execute_tool_intent(risk_map[tool_id]) → submit_tool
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
| `JARVIS_CONVERSATION_BACKEND` | `current` (default), `fake_realtime`, `gemini_live` | `gemini_live` → `current` hasta Stage 2 |

---

## 7. Fuera de Stage 1.5

- Gemini Live / `google-genai`
- Meter PTT / `run_turn` en el dispatcher
- PCM realtime / `send_audio_chunk` callers
- Deep Cursor productivo (`AiOrchestratorDeepAdapter`)
- Fusionar `session_turns` (PTT) con `recent_turns` (texto)
- Consolidación durable a Obsidian

Ver `STAGE_1_MULTI_MODEL_CLOSE_REPORT.md`, ADR-0151, ADR-0152.
