# MULTI_MODEL_CONVERSATION_ARCHITECTURE.md — Arquitectura multi-modelo (Stage 1)

**Estado:** Normativo (Stage 1 — interfaces + fakes)  
**Propietario:** ArchStack LLC  
**Última revisión:** 2026-08-11

---

## 1. Propósito

Definir cómo Jarvis enruta turnos entre tres cerebros sin ceder autoridad a ningún proveedor:

| Capa | Rol | Stage 1 |
|---|---|---|
| **Deterministic** | IntentRouter + fast path / learned / desktop_plan | Producción |
| **Realtime conversation** | Protocol `RealtimeConversationBackend` | `CurrentTextSpeechBackend` (default) o `FakeRealtimeConversationBackend` |
| **Deep reasoning** | Protocol `DeepReasoningBackend` + `DelegatedTask` | `FakeDeepReasoningBackend` |

Gemini Live **no** está implementado en Stage 1. `JARVIS_CONVERSATION_BACKEND=gemini_live` cae a `current`.

---

## 2. Invariantes

1. **AI proposes → Core authorizes → Policy/Broker execute.**  
2. Backends realtime/deep **nunca** reciben `ToolBroker`, Windows, Browser ni filesystem mutable.  
3. Propuestas de herramienta usan `ToolIntentProposal` (provider-neutral), no `ToolProposal` de Cursor.  
4. Cursor sigue siendo el único proveedor de IA de pago autorizado para deep/producción; Gemini Live (Stage 2) es excepción solo-voz documentada aparte.  
5. Default de producción: `ConversationBackendKind.CURRENT`.  
6. Un solo runtime: `ConversationSession` + `ConversationStateMachine` + `MultiModelDispatcher` (no segundo runtime de tests).

---

## 3. Flujo de texto (Stage 1)

```text
run_text_turn(text)
  → IntentRouter.route
  → ModelRouter.route_task → TaskRoute
  → DETERMINISTIC: intent_handler (Policy/Broker)
  → REALTIME: build_realtime context → backend events
       TOOL_INTENT_PROPOSED → MultiModelDispatcher._execute_tool_intent → submit_tool
  → DEEP: register DelegatedTask → FakeDeep async → complete_task
```

PTT / `run_turn` existentes **no** se reescriben: siguen `AudioPipeline.intent_handler`.  
`run_text_turn` es la entrada multi-modelo (tests / Stage 1 / futuros canales texto).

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
| `JARVIS_CONVERSATION_BACKEND` | `current` (default), `fake_realtime`, `gemini_live` | `gemini_live` → `current` en Stage 1 |

---

## 7. Fuera de Stage 1

- Gemini Live / `google-genai`
- Mic obligatorio / audio PCM realtime real
- Consolidación durable a Obsidian
- Sustituir el hot-path PTT por el dispatcher

Ver `STAGE_1_MULTI_MODEL_CLOSE_REPORT.md` y ADR-0151.
