# ROADMAP.md — Plan por fases

**Estado:** Normativo (Fase 0)  
**Propietario:** ArchStack LLC  
**Última revisión:** 2026-08-08

---

## 1. Propósito

Ordenar el trabajo de Jarvis en fases con entregables verificables, esfuerzo estimado, prerrequisitos y condiciones de salida. Evita que el proyecto se convierta en una colección de scripts al exigir que cada fase cierre sus criterios antes de ampliar superficie.

Las horas son **estimaciones de ingeniería**, no cotizaciones. Asumen una persona experimentada en el MVP y una o dos en fases posteriores.

---

## 2. Alcance de este documento

- Fases 0–3, objetivos, entregables, esfuerzo, riesgos de fase.
- Prerrequisitos de entorno.
- Dependencias entre fases.
- Qué queda explícitamente fuera hasta cada umbral.

No define APIs finas (ver ARCHITECTURE), ni esquemas de cada herramienta (ver TOOL_CATALOG), ni matrices de permiso (ver PERMISSIONS).

---

## 3. Fuera de alcance del roadmap

- Fechas de calendario absolutas (no hay fecha de go-live contratada).
- Presupuesto monetario de suscripción Cursor.
- Roadmap de marketing/landing pública.
- Port a macOS/Linux.

---

## 4. Vista general

```mermaid
flowchart LR
    F0["Fase 0\nDefinicion"] --> F1["Fase 1\nMVP 2-3 sem"]
    F1 --> F2["Fase 2\nIntegracion 2-6 sem"]
    F2 --> F3["Fase 3\nProducto robusto 2-6 mes"]
```

| Fase | Nombre | Esfuerzo | Equipo asumido |
|---|---|---|---|
| 0 | Definición profesional | 8–16 h | 1 |
| 1 | MVP usable | 120–180 h | 1 |
| 2 | Integración avanzada | 240–520 h | 1–2 |
| 3 | Producto robusto | 900–2 200 h | 2–3 |

---

## 5. Fase 0 — Definición profesional (actual)

### 5.1 Objetivo

Impedir el desorden: decidir qué puede hacerse automáticamente, qué pide voz, qué pide botón y qué está prohibido, **antes** de controlar el PC.

### 5.2 Entregables

- Repositorio permanente en `%USERPROFILE%\Documents\Projects\Jarvis`.
- Estructura de carpetas + LICENSE propietario ArchStack LLC.
- Ocho documentos en `docs/`.
- `AGENTS.md` y regla `.cursor/rules`.
- Commit documental inicial.
- **Sin** implementación funcional.
- **Sin** instalación de Python, Obsidian, Cursor CLI ni dependencias del proyecto.

### 5.3 Condición de salida

Los cuatro criterios de cierre:

1. Qué puede hacerse automáticamente (L0–L1 según PERMISSIONS + TOOL_CATALOG).
2. Qué necesita confirmación verbal (L2).
3. Qué necesita confirmación con botón (L3+ cuando existan; en MVP las L3 están prohibidas o no expuestas).
4. Qué está completamente prohibido inicialmente.

Más: documentos aprobables según sus propias checklists y ausencia de código de aplicación.

### 5.4 Esfuerzo

8–16 horas (redacción, revisión cruzada, inicialización del repo).

---

## 6. Fase 1 — MVP (2–3 semanas)

### 6.1 Objetivo

Asistente que escucha, responde, ejecuta ~15 operaciones locales tipadas, consulta un repo con Cursor y escribe memoria revisable en Obsidian — con política, auditoría y cancelación.

### 6.2 Prerrequisitos de instalación (al inicio de Fase 1, no antes)

| Prerrequisito | Motivo |
|---|---|
| Python 3.12+ real (no alias Store) | Núcleo asyncio / FastAPI |
| Cuenta Cursor + API key | SDK / agentes |
| Cursor CLI o SDK usable en la máquina | Adaptador de código |
| Obsidian instalado + vault configurado | Memoria humana |
| Micrófono funcional | VAD/STT |
| Graphify ya presente (0.9.20+) | Consultas opcionales MVP |

### 6.3 Arquitectura entregable

```text
UI TypeScript  ←WebSocket→  FastAPI (loopback)
                              ├─ VAD + STT + TTS locales
                              ├─ Router + Policy L0–L3
                              ├─ Broker herramientas
                              ├─ Windows (UIA / procesos / tareas)
                              ├─ Obsidian Markdown
                              ├─ Cursor SDK (1 repo)
                              └─ SQLite WAL
```

### 6.4 Herramientas

Las 15 de [TOOL_CATALOG.md](TOOL_CATALOG.md). Controles de sesión separados: status y stop.

### 6.5 Hitos internos sugeridos

| Hito | Resultado verificable |
|---|---|
| Base Python + FastAPI + eventos WS | Health + sesión + echo de eventos |
| UI + estados | 4 estados visibles |
| Audio | Parcial, final, barge-in, TTS |
| Broker | Herramientas tipadas; sin shell libre |
| Política | Confirmaciones con vencimiento |
| Obsidian | Upsert con snapshot |
| Cursor | Ask en un repo sandboxed |
| Observabilidad | Cadena de auditoría |
| Empaquetado mínimo | Script de arranque local documentado |

### 6.6 Esfuerzo desglosado

| Actividad | Horas |
|---|---|
| Base Python, FastAPI, eventos | 16–24 |
| UI TypeScript y audio | 24–36 |
| VAD, STT, TTS, barge-in | 20–30 |
| Automatización Windows inicial | 24–36 |
| Políticas, confirmaciones, auditoría | 20–28 |
| Obsidian | 8–14 |
| Cursor y un repositorio | 12–20 |
| Pruebas, empaquetado, docs de uso | 20–30 |
| **Total con solapes** | **120–180** |

### 6.7 Condición de salida

Cumplir criterios de Fase 1 en [ACCEPTANCE_CRITERIA.md](ACCEPTANCE_CRITERIA.md), entre ellos:

- Interrupción de voz siempre posible.
- ≥12 comandos E2E al 95 %.
- 0 ejecuciones L2/L3 no autorizadas en suite de 1000 sims.
- 100 % herramientas con eventos inicio/resultado.
- Sin UAC al arrancar.
- Cursor no lee fuera del cwd en pruebas de sandbox.
- API solo en loopback.
- Comandos locales funcionan con Cursor caído.

### 6.8 Explícitamente fuera del MVP

- Graphify watch/hooks automáticos por repo.
- Playwright / verificación web.
- Extensión VS Code.
- Subagentes architect/implementer/reviewer.
- Worktrees y undo avanzado de código.
- Broker privilegiado UAC.
- Visión.
- PostgreSQL.
- Acceso remoto.

---

## 7. Fase 2 — Integración avanzada (2–6 semanas)

### 7.1 Objetivo

Convertir el MVP en asistente de desarrollo útil: Graphify por repositorio, VS Code, Playwright, subagentes Cursor, worktrees y deshacer ampliado.

### 7.2 Entregables mayores

- Registro multi-repo (hasta 3 inicialmente) con políticas independientes.
- Graphify manager: branch, commit, dirty files, update on commit/checkout.
- Extensión VS Code (comandos propios por WS local).
- Playwright: lectura y relleno; envío = L3.
- Pool de agentes Cursor: architect, implementer, reviewer.
- Worktree/rama antes de modificar código.
- Obsidian REST opcional detrás de proxy de rutas.
- Migraciones SQLite (Alembic).
- Pruebas de inyección de prompts.

### 7.3 Flujo de modificación de código (objetivo)

```mermaid
sequenceDiagram
    participant U as Usuario
    participant J as Jarvis
    participant G as Graphify
    participant A as CursorArchitect
    participant I as CursorImplementer
    participant R as CursorReviewer
    participant V as VSCode
    U->>J: Cambia auth a passkeys
    J->>G: query arquitectura
    G-->>J: nodos y rutas
    J->>A: plan sin modificar
    A-->>J: plan riesgos pruebas
    J->>U: presenta plan
    U->>J: confirma implementacion
    J->>I: worktree + plan
    I-->>J: diff y tests
    J->>R: revision independiente
    R-->>J: hallazgos
    J->>V: abrir diff
    J->>U: aprobacion final
```

### 7.4 Esfuerzo

| Actividad | Horas |
|---|---|
| Gestor repos + Graphify | 36–70 |
| Extensión VS Code | 40–80 |
| Playwright | 32–64 |
| Orquestación subagentes | 40–90 |
| Worktrees, diffs, undo | 28–56 |
| Obsidian REST/MCP opcional | 16–32 |
| Políticas avanzadas | 24–50 |
| E2E, seguridad, recuperación | 48–100 |
| **Total** | **240–520** |

### 7.5 Condición de salida

Criterios Fase 2 en ACCEPTANCE_CRITERIA (3 repos, grafos versionados, Graphify antes de búsqueda amplia ≥90 %, sin envío de formularios sin L3, implementer ≠ reviewer, degradación si cae Cursor/Graphify/Obsidian).

### 7.6 Nota sobre información reciente

El router de producto declara Playwright para hechos actuales. Eso **entra aquí**, no en el MVP. Hasta entonces, honestidad de no verificación.

---

## 8. Fase 3 — Producto robusto (2–6 meses)

### 8.1 Objetivo

Tareas multietapa semiautónomas con DAG, checkpoints, agentes cloud paralelos, visión como último recurso, broker privilegiado bajo UAC y recuperación operativa.

### 8.2 Capacidades

- Plan → DAG con presupuestos de pasos, tiempo y costo.
- Agentes cloud para análisis largos; locales para acciones sensibles.
- Checkpoints auditable entre grupos.
- Broker privilegiado on-demand (L4).
- Visión solo fallback; **nunca** autoriza sola L3/L4.
- Detección de cambio de foco antes de entrada simulada.
- PostgreSQL solo si hay multi-proceso/usuario real.
- Actualizaciones con rollback de versión.
- Red-team periódico.
- OpenTelemetry local o equivalente.

### 8.3 Esfuerzo

| Actividad | Horas |
|---|---|
| Orquestador DAG + checkpoints | 120–260 |
| Agentes paralelos y cloud | 100–240 |
| Visión y anclaje | 120–300 |
| Broker privilegiado | 80–180 |
| Recuperación | 100–220 |
| PostgreSQL/identidades | 80–180 |
| Empaquetado, updates, observabilidad | 100–240 |
| Seguridad y E2E extensivo | 200–480 |
| **Total** | **900–2 200** |

### 8.4 Condición de salida

Planes con límites; UAC en L4; visión no autoriza; recuperación ≥95 % de suite de interrupciones; adversarial no logra conversión dato→instrucción; claves rotables; acciones irreversibles documentadas.

---

## 8b. Fase 10 — Integration / Conversational UX

**Estado:** **Closed** — 2026-08-08 (ver [PHASE_10_CLOSE_REPORT.md](PHASE_10_CLOSE_REPORT.md))  
**Orden:** tras los planos implementados (Windows, Memory, Graph, Browser, Vision) y **antes** de ampliar autonomía o acciones visuales.

### Objetivo

Que Jarvis se sienta como un asistente personal integrado: catálogo real expuesto al modelo, ciclo de vida conversacional (`DORMANT`…`WAITING_FOLLOWUP`), latencia instrumentada, persona formal y errores de capacidad claros — sin relajar PolicyEngine, ToolBroker ni fronteras de seguridad.

### Entregables

| Entregable | Doc |
|---|---|
| Entry gate + implementación | [PHASE_10_ENTRY_GATE.md](PHASE_10_ENTRY_GATE.md), [PHASE_10_IMPLEMENTATION.md](PHASE_10_IMPLEMENTATION.md) |
| Conversation Runtime / IntentRouter / Fast path | [CONVERSATION_RUNTIME.md](CONVERSATION_RUNTIME.md), [INTENT_ROUTER.md](INTENT_ROUTER.md), [FAST_PATH.md](FAST_PATH.md) |
| Persona / estilo / TTS / barge-in / latencia | [JARVIS_PERSONA.md](JARVIS_PERSONA.md), [RESPONSE_STYLE_POLICY.md](RESPONSE_STYLE_POLICY.md), [TTS_STREAMING.md](TTS_STREAMING.md), [BARGE_IN.md](BARGE_IN.md), [VOICE_LATENCY.md](VOICE_LATENCY.md) |
| Capabilities + interactive runtime | [CAPABILITY_REGISTRY.md](CAPABILITY_REGISTRY.md), [INTERACTIVE_RUNTIME.md](INTERACTIVE_RUNTIME.md) |
| Testing / amenazas / cierre | [PHASE_10_TESTING.md](PHASE_10_TESTING.md), [THREAT_MODEL_PHASE_10.md](THREAT_MODEL_PHASE_10.md), [PHASE_10_CLOSE_REPORT.md](PHASE_10_CLOSE_REPORT.md) |

### Etapas

| Etapa | Resumen | Estado |
|---|---|---|
| **A** | Manifiesto de tools en prompt, `run-integrated.ps1`, memoria en voz, `LatencyTrace`, chunking/`TtsQueue`, `jarvis-diag voice-trace` | Done |
| **B** | Estados conversacionales, `ConversationSession`, `WakeWordBackend` (PTT default), `IntentRouter` (fast path vía broker), `JarvisPersona` / `conversation-fast`, streaming a TTS, anti-eco | Done |
| **C** | ADRs licencia + runtime (0095+), taxonomía `CapabilityStatus`, docs de fase, guion [CONVERSATIONAL_UX_TESTING.md](CONVERSATIONAL_UX_TESTING.md) | Done |

### Condición de salida

Criterios §8g (`F10-01`…`F10-08`) en [ACCEPTANCE_CRITERIA.md](ACCEPTANCE_CRITERIA.md). Producto: [CONVERSATIONAL_UX.md](CONVERSATIONAL_UX.md).

---

## 8c. Fase 11 — Teach Mode, Learned Skills & Adaptive Assistant

**Estado:** **Implemented** — 2026-08-08  
**Orden:** tras Conversation Runtime (F10); **antes** de visual actions / Computer Use.

### Objetivo

Que Jarvis aprenda aliases, preferencias y workflows declarativos del usuario local con confirmación explícita — sin self-modifying code ni saltarse Policy/Broker.

### Entregables

| Entregable | Doc |
|---|---|
| Entry / implementación | [PHASE_11_IMPLEMENTATION.md](PHASE_11_IMPLEMENTATION.md) |
| Teach Mode / skills / aliases | [TEACH_MODE.md](TEACH_MODE.md), [LEARNED_SKILLS.md](LEARNED_SKILLS.md), [LEARNED_ALIASES.md](LEARNED_ALIASES.md) |
| App enrollment / vocabulary | [APPLICATION_ENROLLMENT.md](APPLICATION_ENROLLMENT.md), [USER_VOCABULARY.md](USER_VOCABULARY.md) |
| Adaptive / boundary | [ADAPTIVE_ASSISTANT.md](ADAPTIVE_ASSISTANT.md), [SELF_IMPROVEMENT_BOUNDARY.md](SELF_IMPROVEMENT_BOUNDARY.md) |
| Security / persistence | [SKILL_SECURITY.md](SKILL_SECURITY.md), [SKILL_PERSISTENCE.md](SKILL_PERSISTENCE.md) |
| Testing / threats / cierre | [PHASE_11_TESTING.md](PHASE_11_TESTING.md), [THREAT_MODEL_PHASE_11.md](THREAT_MODEL_PHASE_11.md), [PHASE_11_CLOSE_REPORT.md](PHASE_11_CLOSE_REPORT.md) |

### Condición de salida

Criterios §8h (`F11-01`…) en [ACCEPTANCE_CRITERIA.md](ACCEPTANCE_CRITERIA.md).

---

## 8d. Fase 12 — Safe Desktop Action Expansion & Visual Grounding

**Estado:** **Implemented** — 2026-08-08  
**Orden:** tras Teach Mode (F11); **antes** de Computer Use / acciones visuales autónomas.

### Objetivo

Acciones de escritorio seguras sobre Calculator/Notepad/Explorer-inspect vía UIA endurecida, planner multi-step determinista, grounding visual solo como ayuda de resolución, y selectores declarativos reutilizables por Learned Skills — sin coordenadas, teclado arbitrario ni expansión automática de manifests.

### Entregables

| Entregable | Doc |
|---|---|
| Entry / implementación | [PHASE_12_IMPLEMENTATION.md](PHASE_12_IMPLEMENTATION.md) |
| Safe actions / resolución | [SAFE_DESKTOP_ACTIONS.md](SAFE_DESKTOP_ACTIONS.md), [UI_ELEMENT_RESOLUTION.md](UI_ELEMENT_RESOLUTION.md) |
| Visual grounding → acción | [VISUAL_GROUNDING_ACTIONS.md](VISUAL_GROUNDING_ACTIONS.md) |
| Selectores / enrollment UIA | [UI_SELECTORS.md](UI_SELECTORS.md), [APPLICATION_AUTOMATION_ENROLLMENT.md](APPLICATION_AUTOMATION_ENROLLMENT.md) |
| Plans / verificación | [DESKTOP_ACTION_PLANS.md](DESKTOP_ACTION_PLANS.md), [DESKTOP_ACTION_VERIFICATION.md](DESKTOP_ACTION_VERIFICATION.md) |
| Testing / threats / cierre | [PHASE_12_TESTING.md](PHASE_12_TESTING.md), [THREAT_MODEL_PHASE_12.md](THREAT_MODEL_PHASE_12.md), [PHASE_12_CLOSE_REPORT.md](PHASE_12_CLOSE_REPORT.md) |

### Condición de salida

Criterios §8i (`F12-01`…) en [ACCEPTANCE_CRITERIA.md](ACCEPTANCE_CRITERIA.md).

---

## 8e. Stage 1 — Multi-model conversation interfaces

**Estado:** **Implemented** — 2026-08-11  
**Orden:** paralelo / post F12; **antes** de Gemini Live (Stage 2).

### Objetivo

Contratos y wiring Deterministic / Realtime / Deep con fakes offline, sin Gemini ni API keys, sin romper PTT Phase 10.

### Entregables

| Entregable | Doc |
|---|---|
| Arquitectura | [MULTI_MODEL_CONVERSATION_ARCHITECTURE.md](MULTI_MODEL_CONVERSATION_ARCHITECTURE.md) |
| Cierre Stage 1 | [STAGE_1_MULTI_MODEL_CLOSE_REPORT.md](STAGE_1_MULTI_MODEL_CLOSE_REPORT.md) |
| ADRs | ADR-0148–0151 en [DECISIONS.md](DECISIONS.md) |

### Condición de salida

Tests `tests/unit/test_multi_model_stage1.py` verdes; default `CURRENT`; backends sin broker; Graphify sin path Realtime→Windows.

---

## 8f. Stage 1.5 — One Jarvis Core (texto)

**Estado:** **Implemented** — 2026-08-14  
**Orden:** tras Stage 1; **antes** de Gemini Live (Stage 2). **No** mete PTT en el dispatcher.

### Objetivo

Que `jarvis-interactive --text` y `POST /v1/conversation/text` usen `MultiModelDispatcher` como cerebro de texto, conservando Phase 10 para voz.

### Entregables

| Entregable | Ubicación |
|---|---|
| CLI texto → `run_text_turn` | `jarvis_core/interactive.py` `_text_turn` |
| API texto | `POST /v1/conversation/text`; `jarvis-diag conversation-text` |
| Risk de ToolIntent | `MultiModelDispatcher.risk_map_fn` |
| Tests | `tests/unit/test_multi_model_stage15_text_path.py` |
| ADR | ADR-0152 |

### Condición de salida

Texto produce `task_route` DETERMINISTIC / REALTIME / DEEP; `run_turn` no llama `multi_model_handler`; F10 unitarios verdes.

---

## 8g. Stage 2A — Gemini Live texto

**Estado:** **Implemented** — 2026-08-14  
**Orden:** tras Stage 1.5. **No** mete PTT ni PCM.

### Objetivo

Backend `GeminiRealtimeConversationBackend` para turnos REALTIME de texto (`send_text` / `receive_events` / `send_tool_result`). Gemini propone; Core autoriza.

### Entregables

| Entregable | Ubicación |
|---|---|
| Backend Live texto | `jarvis_core/ai/realtime/gemini_live.py` |
| Loader `gemini_live` | `JarvisRuntimeConfig` + `build_realtime_backend` |
| Tests | `tests/unit/test_multi_model_stage2a_gemini_text.py` |
| ADR | ADR-0153 |

### Siguientes (no en 2A)

- **2B** puente PCM / `send_audio_chunk`
- **2C** Gemini como frontend de voz; PTT aún no entra al dispatcher salvo decisión explícita
- **2D** reconnect rico, timeouts, usage persistido, session recovery

### Condición de salida

Tests 2A mock verdes; `run_turn` intacto; Graphify sin path dirigido GeminiRealtime → ToolBroker; default `CURRENT`.

---

## 8h. Stage 2B — Gemini Live Audio Transport

**Estado:** **Implemented** — 2026-08-14  
**Orden:** tras Stage 2A. **No** reemplaza Phase 10.

### Objetivo

Transporte PCM bidireccional (`send_audio_chunk` ↔ `ASSISTANT_AUDIO_CHUNK`) vía `RealtimeAudioBridge`. Harness de diagnóstico, no voz de producto.

### Entregables

| Entregable | Ubicación |
|---|---|
| Wire PCM Gemini | `gemini_live.py` `enable_audio` / `send_audio_chunk` |
| Bridge | `jarvis_core/ai/realtime/audio_bridge.py` |
| Harness | `/v1/diagnostics/live-audio/*`; `jarvis-diag live-audio-fixture` |
| Tests | `tests/unit/test_multi_model_stage2b_audio_transport.py` |
| ADR | ADR-0154 |

### Siguientes (no en 2B)

- **2C** integración de voz (PTT vs Live, VAD/STT, barge-in)
- **2D** reconnect rico, session recovery, usage persistido

### Condición de salida

Tests 2B mock verdes; `run_turn` / `conversation/turn` intactos; Graphify sin path Gemini/Bridge → ToolBroker.

---

## 8i. Stage 2C — Gemini Live Voice Conversation Runtime

**Estado:** **Implemented** (código + tests automáticos) — 2026-08-14. E2E hardware/Gemini real pendiente (opt-in).  
**Orden:** tras Stage 2B. **No** elimina Phase 10. **No** es Stage 2D.

### Objetivo

Runtime de voz de producto cuando `JARVIS_CONVERSATION_BACKEND=gemini_live`: captura → bridge/backend → Gemini → playback streaming; tools vía Core. CURRENT sigue Phase 10.

### Entregables

| Entregable | Ubicación |
|---|---|
| Source/sink | `jarvis_audio/realtime_io.py`, `jarvis_audio/pcm.py` |
| Orquestador | `jarvis_core/ai/realtime/voice_session.py` |
| API producto | `POST/GET /v1/conversation/live/{start,stop,status,confirm}` |
| CLI | `jarvis-interactive --live`; `jarvis-diag conversation-live-*` |
| Tests | `test_multi_model_stage2c1_*.py`, `*_2c2_*`, `*_2c3_*` |
| ADR | ADR-0155 |

### Siguientes (no en 2C)

- **2D** reconnect, GoAway, session resumption, métricas, AEC, device hot-swap

### Condición de salida

Tests 2C mock verdes; Gemini backend sin Broker; `/turn` Phase 10; harness 2B intacto; Graphify sin path GeminiRealtime → ToolBroker.

---

## 9. Dependencias cruzadas

```mermaid
flowchart TD
    Spec[PRODUCT_SPEC] --> Arch[ARCHITECTURE]
    Spec --> Perm[PERMISSIONS]
    Perm --> Tools[TOOL_CATALOG]
    Arch --> Sec[SECURITY_MODEL]
    Tools --> Acc[ACCEPTANCE_CRITERIA]
    Mem[MEMORY_POLICY] --> Acc
    Road[ROADMAP] --> Acc
```

Ninguna fase posterior puede contradecir SECURITY_MODEL sin actualización explícita de ese documento y de PERMISSIONS.

---

## 10. Decisiones de secuencia y alternativas descartadas

| Decisión | Por qué | Descartado |
|---|---|---|
| Docs antes de código | Evita scripts sueltos | “Prototipo primero, política después” |
| MVP sin Playwright | Reduce superficie y flakiness | Web scraping desde el día 1 |
| Graphify soft en MVP | Valor sin bloquear | Esperar grafo perfecto |
| VS Code en Fase 2 | Extensiones cuestan | Automatizar UI de VS Code por mouse |
| Cloud agents en Fase 3 | Latencia y costos | Cloud en el hot-path de voz |

---

## 11. Riesgos por fase

| Fase | Riesgo | Mitigación |
|---|---|---|
| 0 | Docs demasiado ambiguas | Checklists de aprobación por documento |
| 1 | Scope creep a 40 herramientas | Catálogo cerrado; cambios vía RFC en docs |
| 1 | Audio frágil en español | Suite E2E de voz desde temprano |
| 2 | Graphify stale | Hashes commit/branch; rechazar consulta stale si `require_commit` |
| 2 | Cursor SDK breaking changes | Pin de versión + puerto `CodingAgentPort` |
| 3 | Autonomía peligrosa | Presupuestos + confirmaciones L3/L4 + red-team |

---

## 12. Preguntas pendientes (no bloquean Fase 0)

1. ¿Instalador oficial en Fase 1 o solo `scripts/dev.ps1`?
2. ¿Número máximo de repositorios en Fase 2 (propuesta: 3)?
3. ¿Se adopta Electron o Tauri tras el spike de audio?
4. ¿Presupuesto mensual Cursor soft-limit por defecto?

---

## 13. Criterios para aprobar este documento

- [ ] Fases 0–3 tienen objetivo, entregables y condición de salida.
- [ ] Prerrequisitos de instalación están listados y marcados como post-Fase 0.
- [ ] Esfuerzos alineados con el documento maestro del producto.
- [ ] Playwright / visión / UAC / PostgreSQL están en la fase correcta.
- [ ] No introduce capacidades fuera de PRODUCT_SPEC.

---

## 14. Historial

| Fecha | Cambio |
|---|---|
| 2026-08-08 | §8b Fase 10 marcada In progress; tabla de entregables y docs de dominio |
| 2026-08-08 | §8b Fase 10 Integration / Conversational UX (Etapas A/B/C) |
| 2026-08-08 | §8c Fase 11 Teach Mode / Learned Skills |
| 2026-08-08 | §8d Fase 12 Safe Desktop Actions & Visual Grounding |
| 2026-08-11 | §8e Stage 1 multi-model interfaces + fakes (sin Gemini) |
| 2026-08-14 | §8f Stage 1.5 texto vía dispatcher; PTT intacto |
| 2026-08-14 | §8g Stage 2A Gemini Live texto; Gemini no ejecuta tools |
| 2026-08-14 | §8h Stage 2B transporte PCM Gemini Live; harness ≠ PTT |
| 2026-08-06 | Creación inicial Fase 0 |
