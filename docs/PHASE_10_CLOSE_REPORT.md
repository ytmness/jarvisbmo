# PHASE_10_CLOSE_REPORT.md — Informe de cierre

**Estado:** Pass parcial (offline + markers reales automatizables) — sesión de voz manual pendiente del operador  
**Fecha:** 2026-08-08  
**Branch / HEAD base:** `main` @ `a8f1f18` (F9) + cierre F10 WIP salvado

## Resumen ejecutivo

Fase 10 cierra el Conversation Runtime sobre los planos F1–F9: state machine conversacional, wake PTT, IntentRouter + fast path Policy/Broker, CapabilityRegistry + ToolCapabilityContext sin risk levels, persona/estilo, model routing (`conversation-fast` + `complex-reasoning`), TTS unificado con `TtsQueue`, barge-in por intención, latencia persistida en `audio_metrics`/`conversation_turns`, runner `jarvis-interactive` y suites default/`conversational_real` verdes. Gates Cursor vision/developer real permanecen diferidos por rotación de credencial.

## Criterios F10

| ID | Criterio | Estado | Evidencia |
|----|----------|--------|-----------|
| F10-01 | Manifiesto tools en prompt | Pass | `ToolCapabilityContextBuilder` → `ai.ask(capability_text=...)`; sin `[L1]`/`[L2]` |
| F10-02 | Fast path no omite Policy/Broker | Pass | `app.py` `_intent_handler` → `submit_tool` → broker |
| F10-03 | `speech_end_to_first_audio` en LatencyTrace | Pass | `latency.py` + `trace.persist` → `audio_metrics`; tests phase10_gaps |
| F10-04 | Frase sueño → `DORMANT` | Pass | IntentRouter + VoiceSleepMatcher + conversational_real |
| F10-05 | Wake solo `commercial_use_verified=true` | Pass | `wakeword/__init__.py` gate |
| F10-06 | `hey_jarvis` no cargable | Pass | `PROHIBITED_MODEL_IDS` + tests |
| F10-07 | SAPI TTS default producción | Pass | sin Piper GPL |
| F10-08 | capability-matrix NOT_IMPLEMENTED ≠ POLICY_DENIED | Pass | enum + `capability_errors.classify_tool_result` |

Definition of Done documental F10-01…F10-08 = Pass. Criterio de producto «sesión de voz manual 30 pasos» = **runbook entregado** (operador).

## Métricas de latencia (sample)

| Métrica | N | p50 | Notas |
|---------|---|-----|-------|
| `speech_end_to_first_audio_ms` (fast_path, FakeSpeech 50ms) | 5 | ~0.3 ms | Instrumentación post-F10; no comparable a SAPI real |
| Pre-F10 (`a8f1f18`) | — | n/a | Latencia conversacional **no** se persistía como métrica de producto en `audio_metrics` |
| Mejora medible | — | — | Antes: métrica ausente / incompleta. Después: spans derivados + persistencia + diag `conversation-metrics` |

Objetivos numéricos de clase FAST_PATH/CONVERSATION/WEB/VISION: diferidos a benchmark con SAPI+mic reales (punto 31).

## Pytest / markers

| Suite | Resultado |
|-------|-----------|
| Default (addopts) | **326 passed** |
| `test_phase10_*` + gaps | Pass |
| `conversational_real` | Pass (Windows real + push_to_talk fixture) |
| `windows_real` / `vision_real` / `wgc_real` | Pass (cuando seleccionados) |
| `browser_real` / `graphify_real` / `memory_real` | Pass (cuando seleccionados) |
| `conversation_cursor_real` | Deferred — credential rotation |
| `cursor_vision_*` / `cursor_developer_real` | Deferred — credential rotation |

## Componentes entregados

| Área | Implementación |
|------|----------------|
| State machine | `ConversationStateMachine` 12 estados + mirror desde `AudioPipeline` |
| Wake | `PushToTalkWakeBackend` (default), `FakeWakeWordBackend`, `CommercialLocalWakeWordBackend` slot |
| Activation | `ConversationSession.activate()` arma PTT; API/CLI/interactive |
| IntentRouter | hybrid rules + AI fallback; SYSTEM; volumen relativo |
| Fast path | ToolRequest → Policy → Broker; action_* latency marks |
| CapabilityRegistry | IMPLEMENTED / DEFERRED / DISABLED / REGISTERED_NOT_IMPLEMENTED |
| Tool exposure | `ToolCapabilityContextBuilder` single source |
| Identity | GENERAL_INSTRUCTIONS sin negar Windows tools listadas |
| Context | Selective packs + budgets + session block |
| Persona / style | `JarvisPersona` + `ResponseStylePolicy` |
| ModelRouter | conversation-fast / web / vision / developer / complex-reasoning + vision UNKNOWN gate |
| TTS | Unified `TtsQueue` under barge-in + stream |
| Barge-in | VAD gate ≠ InterruptionIntentDetector; min_speech ≥700; no AEC doc |
| Interactive | `jarvis-interactive --diagnostic-logs` |
| Persistence | `0010_conversation_runtime.sql` wired |

## ADRs

ADR-0095…0110 en `DECISIONS.md` (runtime, router, fast path, capability context, persona, style, model routing, TTS chunking, barge-in intent, latency, fake warning, capability taxonomy).

## Deudas aceptadas

| Deuda | Razón |
|-------|-------|
| Wake comercial limpio | Sin asset verificado; PTT default |
| TTS neuronal | Piper GPL incompatible |
| `conversation_cursor_real` | Rotación de credencial pendiente |
| `file.*` / `task.run_registered` | DEFERRED |
| Sesión de voz manual 30 pasos | Requiere operador + mic; runbook en `CONVERSATIONAL_UX_TESTING.md` |
| Benchmark SAPI real before/after | Pre-F10 sin métrica comparable; baseline instrumentada post-F10 |

## No avanzado (fronteras)

Sin visual actions, mouse coordinates, teclado arbitrario, Computer Use, browser auth persistente, shell libre, wake NonCommercial, Piper GPL.

## Firma de cierre

| Rol | Nombre | Fecha |
|-----|--------|-------|
| Implementación | Cursor Agent (salvage + cierre F10) | 2026-08-08 |
| Revisión amenaza | Ver THREAT_MODEL_PHASE_10.md | 2026-08-08 |
