# STAGE_1_MULTI_MODEL_CLOSE_REPORT.md

**Fecha:** 2026-08-11  
**Alcance:** Interfaces + fakes + wiring runtime — **sin Gemini**.

---

## Entregado

| Área | Artefacto |
|---|---|
| Contratos | `packages/ai-contracts` — task/realtime/tool_intent/delegation/deep/persona_profile/episodic |
| Config | `JarvisRuntimeConfig.conversation_backend` + `JARVIS_CONVERSATION_BACKEND` |
| Router | `ModelRouter.route_task` → `TaskRoute` |
| Backends | `FakeRealtimeConversationBackend`, `CurrentTextSpeechBackend`, `FakeDeepReasoningBackend` |
| Dispatcher | `MultiModelDispatcher` en `jarvis_core.ai.multi_model` |
| Sesión | `ConversationSession.run_text_turn` + `active_tasks` / `recent_turns` / helpers |
| Wiring | `AppContext.create_session` asigna `multi_model_handler` |
| Episodic | `InMemoryEpisodicJournal` + `FakeMemoryConsolidator` (proposals only) |
| Tests | `tests/unit/test_multi_model_stage1.py` (13 passed) |
| Docs | este reporte, `MULTI_MODEL_CONVERSATION_ARCHITECTURE.md`, ADR-0151 |

---

## Verificaciones

- Calculator → `DETERMINISTIC`
- “qué onda” → `REALTIME_CONVERSATION` (`fake_realtime`)
- “race condition BrowserService” → `DEEP_REASONING` + `DelegatedTask` concurrente con acción local
- ToolIntent solo vía `submit_tool` / Policy/Broker; backend sin `broker`/`windows`
- Contexto realtime sin graph/memory_full/full catalog
- Persona idéntica entre `current` y `fake_realtime`
- Episodic ≠ durable; consolidator no escribe Obsidian
- Default prod `CURRENT`; `gemini_live` cae a `current`
- Regresión Phase 10 conversation: 26 passed

### Graphify

- `graphify extract . --mode deep --code-only` → `graphify-out/graph.json`
- `graphify explain ToolIntentProposal`
- Path dirigido `FakeRealtimeConversationBackend` → `ToolBroker` / `WindowsControlService`: **ninguno** (aislamiento OK)
- Path undirected solo vía factory `create_session` / `app.py` (wiring), no ejecución desde el backend

---

## No entregado (Stage 2+)

- Gemini Live / API keys / audio realtime real
- Deep adapter Cursor productivo en `run_text_turn`
- Sustitución del pipeline PTT por el dispatcher

---

## Cómo probar

```bash
JARVIS_WINDOWS_MODE=fake JARVIS_VISION_MODE=fake JARVIS_AUDIO_MODE=fake \
  pytest tests/unit/test_multi_model_stage1.py -q
```

`JARVIS_CONVERSATION_BACKEND=fake_realtime` (o config equivalente) en tests Stage 1.
