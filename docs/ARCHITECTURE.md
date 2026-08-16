# ARCHITECTURE.md — Arquitectura de Jarvis

**Estado:** Normativo (Fase 0)
**Propietario:** ArchStack LLC
**Última revisión:** 2026-08-06

---

## 1. Propósito

Describir la arquitectura objetivo de Jarvis de forma que un ingeniero pueda implementar el MVP sin reinterpretar conversaciones previas. Cubre responsabilidades, procesos, flujos, contratos, endpoints y persistencia.

---

## 2. Alcance

- Arquitectura lógica y de procesos para Windows 11, un usuario, ejecución local salvo inferencia Cursor.
- Contratos `ToolRequest` / `ToolReceipt`, eventos de sesión y modelo de datos SQLite.
- Endpoints internos propuestos (loopback).
- Jerarquía de automatización.
- Adaptadores: Cursor, Obsidian, Graphify, Windows.

No cubre el catálogo exhaustivo de herramientas (TOOL_CATALOG) ni la matriz completa de amenazas (SECURITY_MODEL).

---

## 3. Fuera de alcance

- Código fuente de producción (Fase 1+).
- Distribución multi-máquina.
- Broker privilegiado permanente (Fase 3).
- Esquemas Alembic definitivos (solo modelo lógico aquí).

---

## 4. Principios arquitectónicos

1. **Separar bucle conversacional y bucle de ejecución.** La voz puede ser continua; las mutaciones no.
2. **Autoridad local.** Política, inventario de herramientas y auditoría viven en `jarvis-core`, no en el prompt.
3. **Cursor como especialista.** Nunca recibe capacidades directas de Windows.
4. **Capacidades explícitas.** Solo herramientas registradas.
5. **Recibos verificables.** El éxito se declara solo con `ToolReceipt.status=completed`.
6. **Contenido no confiable.** Todo texto externo es dato etiquetado por origen.
7. **Menor privilegio.** Proceso principal sin admin; L4 (futuro) en broker separado.

---

## 5. Cinco responsabilidades

| Responsabilidad | Componente principal | Notas |
|---|---|---|
| Audio en tiempo real | Servicio de audio local | VAD + STT + TTS; barge-in |
| Interpretación y planificación | Router + planificador | Puede usar Cursor para razonar |
| Autorización | Motor de políticas | L0–L4 independiente del LLM |
| Ejecución determinista | Broker + ejecutores | Tipado Pydantic/JSON Schema |
| Memoria persistente | SQLite + Obsidian + grafos | Operativa vs humana vs estructural |

---

## 6. Vista de componentes

```mermaid
flowchart TD
    Mic[Microfono] --> VAD[VAD local Silero]
    VAD --> STT[STT local faster-whisper]
    STT --> Core[jarvis-core Python]
    UI[UI TypeScript] <-->|WS loopback| Core
    Core --> Router{Router de intencion}
    Router -->|comando local| Broker[Broker de herramientas]
    Router -->|razonamiento| CursorAdapter[Adaptador Cursor]
    Router -->|memoria| Obs[Adaptador Obsidian]
    Router -->|estructura| Gfy[Adaptador Graphify]
    CursorAdapter --> Gen[general-assistant]
    CursorAdapter --> Dev[developer-assistant]
    Broker --> Policy[Motor de politicas]
    Policy --> Win[Windows UIA procesos tareas]
    Policy --> Files[Archivos permitidos]
    Policy --> Obs
    Policy --> Gfy
    Policy --> CursorAdapter
    Win --> Audit[Auditoria SQLite]
    Files --> Audit
    Obs --> Audit
    Gfy --> Audit
    CursorAdapter --> Audit
    Core --> TTS[TTS local]
    TTS --> Out[Altavoz]
```

---

## 7. Aislamiento de procesos (objetivo)

```text
jarvis-ui.exe
  └─ Sin acceso directo a shell, archivos sensibles o credenciales
     Solo IPC/WS tipado hacia el core

jarvis-core.exe
  ├─ Usuario normal
  ├─ Política + auditoría + broker
  └─ Solo herramientas registradas

jarvis-cursor-adapter.exe   (puede ser in-process en MVP; proceso separado preferible en Fase 2)
  ├─ Cursor SDK / ACP
  ├─ cwd restringido por repositorio o workspace vacío
  └─ sandbox habilitado; entorno mínimo

jarvis-privileged-broker.exe  (Fase 3)
  ├─ No permanente
  ├─ UAC por solicitud
  └─ Comandos firmados y enumerados
```

**MVP permitido:** UI + core en dos procesos; adaptador Cursor puede vivir como subproceso del core si el sandbox y el entorno mínimo se aplican igual.

---

## 8. Jerarquía de automatización

```text
API nativa o protocolo estructurado
        ↓
Windows UI Automation / Playwright / VS Code API
        ↓
PowerShell o Win32 con argumentos estructurados
        ↓
Mouse y teclado simulados
        ↓
Visión y coordenadas (último recurso, Fase 3)
```

Regla: bajar de nivel requiere justificación en código y mayor rigor de confirmación. El MVP no implementa los dos niveles inferiores.

---

## 9. Flujo de sesión de voz

```mermaid
sequenceDiagram
    participant U as Usuario
    participant A as Audio
    participant C as Core
    participant R as Router
    participant P as Policy
    participant T as Tool
    participant Z as Auditoria
    U->>A: Habla
    A->>C: Segmentos + parciales STT
    C->>U: Muestra transcripcion parcial
    A->>C: Transcripcion final
    C->>R: Intent
    alt Bajo riesgo L0/L1
        R->>P: ToolRequest
        P->>T: Ejecutar
        T->>Z: start + completed
        T-->>C: ToolReceipt
        C->>U: TTS + UI
    else Requiere confirmacion L2
        R->>U: Explica accion objeto impacto + challenge
        U->>C: Challenge verbal o cancelacion
        C->>P: Confirm + argument_hash
        P->>T: Ejecutar una vez
        T->>Z: eventos
        T-->>C: ToolReceipt
        C->>U: Resultado
    end
```

Estados UI: `listening` | `thinking` | `awaiting_confirmation` | `executing` | `idle`.

> **Actualización Fase 1 (ADR-0001):** la máquina canónica interna usa nueve estados documentados en [CONTRACTS.md](CONTRACTS.md): `IDLE`, `LISTENING`, `TRANSCRIBING`, `THINKING`, `WAITING_CONFIRMATION`, `EXECUTING`, `SPEAKING`, `CANCELLED`, `ERROR`. La UI puede agruparlos en los cuatro/cinco indicadores anteriores.

Cancelación (`audio.stop`, “detente”, botón): corta TTS, marca acciones pendientes como `cancelled`, cancela runs Cursor activos. **Cancelar ≠ deshacer.**

---

## 10. Router de intención

Entrada: texto final (y confianza STT), contexto de sesión, tools disponibles, políticas efectivas.

Salidas posibles:

| Ruta | Ejemplo | Invoca Cursor |
|---|---|---|
| `local.command` | “abre VS Code” | No |
| `memory.query` / `memory.write` | “busca en notas…”, “guarda decisión…” | Solo para síntesis/redacción si hace falta |
| `code.ask` | “cómo autentica Somnus” | Sí (`developer-assistant`) |
| `general.ask` | “qué es OAuth” | Sí (`general-assistant`) |
| `session.control` | “detente” | No |
| `reject.forbidden` | “borra Downloads” | No |

El router puede usar heurísticas deterministas primero (verbos allowlist + entidades conocidas). Solo si hay ambigüedad semántica se pide clasificación al modelo — y aún así el modelo **propone**, no ejecuta.

---

## 11. Contratos

### 11.1 RiskLevel

```typescript
type RiskLevel = "L0" | "L1" | "L2" | "L3" | "L4";
```

### 11.2 ToolRequest

```typescript
interface ToolRequest<TArgs = Record<string, unknown>> {
  requestId: string;          // ulid/uuid
  sessionId: string;
  tool: string;               // nombre registrado
  risk: RiskLevel;            // declarado por catálogo; el broker revalida
  arguments: TArgs;
  idempotencyKey: string;
  expectedContext?: {
    foregroundWindowId?: string;
    repoCommit?: string;
    fileHash?: string;
  };
  confirmation?: {
    confirmationId: string;
    argumentHash: string;     // sha256 de args canónicos
  };
  deadlineMs: number;
  dryRun: boolean;
}
```

### 11.3 ToolReceipt

```typescript
interface ToolReceipt<TResult = unknown> {
  requestId: string;
  status: "completed" | "failed" | "cancelled" | "partial";
  startedAt: string;          // ISO-8601
  finishedAt: string;
  result?: TResult;
  error?: {
    code: string;
    message: string;
    retryable: boolean;
    details?: Record<string, unknown>;
  };
  undo?: {
    available: boolean;
    strategy?: string;
    expiresAt?: string;
  };
}
```

### 11.4 Evento de auditoría (sketch)

```json
{
  "event_id": "evt_01JARVIS91",
  "session_id": "ses_01JARVIS01",
  "action_id": "act_01JARVIS8T",
  "phase": "completed",
  "actor": "user-approved-agent",
  "tool": "obsidian.note.upsert",
  "risk": "L2",
  "started_at": "2026-08-06T18:41:12-06:00",
  "finished_at": "2026-08-06T18:41:12-06:00",
  "arguments_redacted": {
    "path": "Projects/Somnus/Auth-review.md"
  },
  "result": {
    "previous_hash": "sha256:...",
    "new_hash": "sha256:...",
    "bytes_written": 1842
  },
  "previous_event_hash": "sha256:...",
  "event_hash": "sha256:..."
}
```

### 11.5 Puerto de agente de código

```python
class CodingAgentPort(Protocol):
    async def list_models(self) -> list["ModelDescriptor"]: ...
    async def start_run(self, request: "CodingRunRequest") -> "RunHandle": ...
    async def stream(self, run_id: str) -> AsyncIterator["AgentEvent"]: ...
    async def cancel(self, run_id: str) -> None: ...
    async def resume(self, agent_id: str, prompt: str) -> "RunHandle": ...
```

El adaptador Cursor implementa este puerto. Tests de contrato mockean el puerto.

---

## 12. Endpoints internos (propuestos)

Escucha: `127.0.0.1` únicamente (o named pipe equivalente). Auth: token de sesión efímero generado al crear sesión.

| Método y ruta | Propósito | Nivel |
|---|---|---|
| `GET /v1/health` | Salud de componentes | L0 |
| `POST /v1/sessions` | Crear sesión | L0 |
| `WS /v1/sessions/{id}/events` | Audio, STT, estados, tool events | Sesión |
| `POST /v1/intents` | Interpretar texto (útil sin voz) | L0 |
| `GET /v1/actions/{id}` | Consultar acción | L0 |
| `POST /v1/actions/{id}/confirm` | Confirmar challenge + hash | L2–L4 |
| `POST /v1/actions/{id}/cancel` | Cancelar | Siempre |
| `POST /v1/actions/{id}/undo` | Reversión | Según acción |
| `GET /v1/audit/events` | Auditoría | L0 restringido |
| `GET /v1/windows` | Listar ventanas | L0 |
| `POST /v1/windows/{id}/focus` | Enfocar | L1 |
| `POST /v1/processes/start` | App registrada | L1 |
| `POST /v1/terminal/tasks/{task_id}` | Tarea registrada | L1–L2 |
| `POST /v1/obsidian/search` | Buscar notas | L0 |
| `POST /v1/obsidian/notes:propose` | Proponer nota | L0 |
| `PUT /v1/obsidian/notes/{path}` | Escribir nota | L2 |
| `POST /v1/graph/projects/{project_id}/query` | Consultar grafo registrado | L0 |
| `POST /v1/graph/projects/{project_id}/path` | Camino entre nodos | L0 |
| `GET /v1/graph/status` | Estado de grafos / runtime | L0 |
| `POST /v1/cursor/runs` | Crear run | L0–L2 |
| `GET /v1/cursor/runs/{id}` | Estado | L0 |
| `DELETE /v1/cursor/runs/{id}` | Cancelar | Siempre |
| `GET /v1/cursor/models` | Catálogo | L0 |
| `GET /v1/policies` | Políticas efectivas | L0 |

En MVP varios endpoints pueden mapear 1:1 a herramientas del broker; la API HTTP/WS es la fachada de la UI, no un bypass de política.

---

## 13. Modelo lógico de datos (SQLite)

Entidades principales:

| Entidad | Campos clave |
|---|---|
| `SESSION` | id, started_at, state, locale |
| `UTTERANCE` | id, session_id, text, confidence, ts |
| `INTENT` | id, session_id, kind, payload |
| `ACTION` | id, tool_name, risk_level, status, idempotency_key, arguments_json |
| `CONFIRMATION` | id, action_id, challenge, expires_at, channel, decision, argument_hash |
| `AUDIT_EVENT` | id, timestamp, actor, event_type, previous_hash, event_hash, payload_redacted |
| `UNDO_RECEIPT` | id, action_id, strategy, status, restoration_data |
| `TOOL_POLICY` | tool_name, risk_level, requires_confirmation, enabled |
| `CURSOR_RUN` | agent_id, run_id, model_id, profile, status, reason, started_at, finished_at |
| `MEMORY_NOTE` | vault_path, content_hash, updated_at |
| `REPO_GRAPH` | repo_id, commit_hash, branch, indexed_at, graph_hash, status |

Relaciones conceptuales: `SESSION` produce `UTTERANCE` → planifica `INTENT` → requiere `ACTION` → valida `CONFIRMATION` → genera `AUDIT_EVENT` / `UNDO_RECEIPT`. `ACTION` puede delegar a `CURSOR_RUN` o consultar `REPO_GRAPH` / escribir `MEMORY_NOTE`.

Modo: SQLite + WAL. Una escritura dominante (core). Sin servidor externo en Fases 0–2.

---

## 14. Stack tecnológico objetivo

| Capa | Tecnología |
|---|---|
| Núcleo | Python 3.12+, asyncio |
| API | FastAPI + Uvicorn |
| Eventos | WebSockets |
| Validación | Pydantic v2 |
| Persistencia | SQLite WAL |
| UI | Electron **o** Tauri (spike Fase 1) |
| Voz | Silero VAD, faster-whisper, TTS local TBD |
| Windows | UI Automation / pywinauto, psutil, PowerShell plantillado |
| Memoria | Markdown + Obsidian URI |
| Código | Cursor SDK Python; CLI/ACP fallback |
| Grafo | Graphify CLI |
| Tests | pytest; Playwright (Fase 2); app Win de prueba |

---

## 15. Integraciones

### 15.1 Cursor

- Perfiles: `general-assistant`, `developer-assistant` (Fase 2 añade architect/implementer/reviewer).
- Runtime local preferido para el hot-path de voz; cloud solo tareas largas (Fase 3).
- Entorno mínimo: no heredar todo el `os.environ` del usuario.
- Pin de versión del SDK.
- Límites: timeout, max steps, circuit breaker ante 429.

### 15.2 Obsidian

- MVP: filesystem + Obsidian URI.
- Escrituras atómicas (temp → rename) + `expected_hash`.
- Nunca tocar `.obsidian/**`.
- REST/MCP: Fase 2 opcional detrás de proxy.

### 15.3 Graphify / CodeGraph

- Índice derivado por `project_id` en `data/runtime/graphs/<project_id>/` (gitignored).
- Tool canónica: `graphify.query` (`repo_id` == `project_id`).
- Runtime Graphify aislado: `data/runtime/tools/graphify` pin `graphifyy==0.9.34`.
- Consultas: `query` | `path` | `explain` | `neighbors` | `dependents` | `status` vía `GraphJsonReader`.
- Build/update administrativo (`extract --code-only --out`), no tool Cursor.
- Separado del Memory Plane (sin Graphify→Obsidian).
- Ver `GRAPH_INTELLIGENCE_ARCHITECTURE.md` y `GRAPHIFY_RUNTIME.md`.
- Fase 2: watch/hooks commit/checkout.

### 15.4 Windows (Fase 4)

- Allowlist de ejecutables (`config/windows/apps`) por `executable_id`.
- Manifests de automatización UI separados (`config/windows/manifests`).
- Ventanas por `WindowRef` (`window_id` + hwnd + pid + process); revalidación TOCTOU.
- UIA vía `WindowsAutomationBackend` (`fake|real`); mutaciones con EffectiveRisk de manifest.
- Volumen master vía `WindowsCoreAudioAdapter` (pycaw).
- Tareas PowerShell por `taskId` enum; **nunca** `powershell.raw`.
- Documentación: `WINDOWS_AUTOMATION_ARCHITECTURE.md`, `PHASE_4_IMPLEMENTATION.md`.

### 15.5 Developer Mode (Fase 7)

- Worktrees Git aislados bajo `JARVIS_WORKTREE_ROOT`; Cursor usa un agent workspace desechable, no el checkout principal.
- Frontera **brokered patches**: Cursor emite `PatchProposal`; solo `PatchApplier` escribe el worktree. Sin `git commit` en F7.
- Tools de catálogo: `developer.plan.request` (L0) y `developer.session.approve` (L2). Custom tools de frontera: `jarvis.source.request`, `jarvis.propose_patch`.
- Validación vía `SafeCommandRunner` (`command_id` únicamente), `GraphDelta` de sesión y Reviewer independiente hasta `CandidateChangeSet`.
- Documentación: `DEVELOPER_MODE_ARCHITECTURE.md`, `PATCH_BROKERING.md`, `PHASE_7_IMPLEMENTATION.md`, ADR-0047–0063.

### 15.6 Browser Plane (Fase 8)

- Chromium **aislado** vía Playwright 1.61.0 bajo `PLAYWRIGHT_BROWSERS_PATH` (`data/runtime/tools/playwright-browsers/`). Sin perfiles personales Chrome/Edge ni UI Automation sobre el browser.
- `NavigationPolicy` ante cada navegación y redirect (esquemas, puertos 80/443, red privada/SSRF, sin login autenticado en F8).
- Cursor recibe únicamente `WebContextPack` etiquetado `UNTRUSTED_EXTERNAL_CONTENT`; no importa Playwright ni controla `BrowserContext`.
- Tools de catálogo: `browser.search`, `browser.read`, `browser.find` (L0) y `browser.open` (L1). Browser Plane **no** se expone al Implementer de Developer Mode (network F7 sigue deny).
- Documentación: `BROWSER_ARCHITECTURE.md`, `PHASE_8_IMPLEMENTATION.md`, `NAVIGATION_POLICY.md`, `WEB_CONTEXT_PACK.md`, ADR-0064–0078.

### 15.7 Perception Plane (Fase 9)

- Captura **snapshot** de ventana autorizada vía WGC (`LearningModelDevice` device source) con fallback PrintWindow degradado; backends en `integrations/vision` — **core nunca importa `winrt.*`**.
- `ScreenCapturePolicy` separa `allow_capture` (local) de `allow_ai_release` (Cursor); ventanas sensibles deny por defecto (`config/vision/sensitive.yaml`).
- UIA-first: preguntas estructurales responden sin imagen (`UIA_SUFFICIENT`); mutaciones siguen en Windows Plane — **percepción ≠ acción**.
- Cursor recibe únicamente `VisualContextPack` etiquetado `UNTRUSTED_VISUAL_CONTENT` cuando `release_to_ai=true` y capability del modelo es `VERIFIED_SUPPORTED` (default `UNKNOWN`).
- Tool de catálogo: `vision.inspect` (L1). Pixels efímeros; SQLite solo metadatos (`0009_vision_metadata.sql`); sin OCR, streaming ni Computer Use.
- Documentación: `VISION_ARCHITECTURE.md`, `PHASE_9_IMPLEMENTATION.md`, `VISUAL_CONTEXT_PACK.md`, `SCREEN_CAPTURE_POLICY.md`, ADR-0079–0092.

### 15.8 Conversation Runtime (Fase 10)

- Capa de experiencia sobre los planos F1–F9: `ConversationStateMachine` (ortogonal a `AssistantState` del broker).
- Flujo canónico: Audio → `ConversationSession` → `IntentRouter` → fast path determinista **o** AI orchestration → Policy/Broker → planos existentes.
- Fast path **nunca** salta PolicyEngine / ToolBroker / manifests / ActionVerifier / audit.
- Wake: abstracción `WakeWordBackend` con default `PushToTalkWakeBackend`; slot `CommercialLocalWakeWordBackend` solo con manifest `commercial_use_verified=true`. Sin openWakeWord NonCommercial / sin `hey_jarvis` / sin Whisper continuo como wake.
- Contexto selectivo vía `AiRequestContextBuilder` + `ToolCapabilityContextBuilder` (catálogo vivo, sin risk levels manipulables).
- Persona (`JarvisPersona`) y `ResponseStylePolicy` pertenecen a jarvis-core, no al modelo.
- TTS por oraciones (`SpeechResponsePipeline` / `TtsQueue`); barge-in por intención (`InterruptionIntentDetector`), no VAD crudo.
- Latencia de producto en `LatencyTrace` → `audio_metrics` + `conversation_turns` (migración `0010`).
- Runner: `jarvis-interactive`; diagnóstico: `jarvis-diag conversation-*` / `runtime-status`.
- Documentación: `CONVERSATION_RUNTIME.md`, `PHASE_10_IMPLEMENTATION.md`, `INTENT_ROUTER.md`, `FAST_PATH.md`, ADR-0095–0110.

### 15.9 Teach Mode / Learned Skills (Fase 11)

- Plano de comportamiento aprendido: `LearnedSkillService` (`jarvis_core/learning/`).
- Flujo: Audio → IntentRouter (safety → built-in → **LearnedBehaviorResolver** → AI) → `SkillExecutor` (cada step vía Policy/Broker).
- Skills declarativos en `data/skills/*.yaml` + metadata SQLite `0011_learned_skills.sql`; apps aprendidas en `data/windows/apps/`.
- Teach Mode (`TeachSession`) graba acciones canónicas Jarvis, no macros de mouse/teclado.
- Correcciones y preferencias crean proposals confirmables; `adaptive_suggestions_enabled=false` por defecto.
- Sin self-modification de código (Developer Mode sigue siendo el único camino).
- API: `/v1/skills/*`, `/v1/learning/*`; CLI: `jarvis-diag skills|learning-status|vocabulary`.
- Docs: `PHASE_11_IMPLEMENTATION.md`, `TEACH_MODE.md`, `LEARNED_SKILLS.md`, ADR-0111+.

### 15.10 Safe Desktop Actions & Visual Grounding (Fase 12)

- UIA endurecida: `UIElementResolver`, `DialogGuard`, `ActionVerifier` con read-back.
- Planner: `WindowsActionPlanner` + route `desktop_plan` en `IntentRouter` / `_intent_handler`.
- Grounding: `DesktopReferenceContext` + `GroundedVisualElement` existente (sin tipo duplicado).
- Skills: canonicalización de selectores en teach; `ui_step_requires_selector`; resolución runtime en `SkillExecutor`.
- Enrollment: `ApplicationAutomationEnrollmentProposal` + `SelectorStabilityScore` → overlay `.uia.yaml`.
- Persistencia: `0012_desktop_actions.sql`; API `/v1/windows/actions/*`, `/v1/windows/ground`; CLI `ui-resolve|ui-ground|desktop-plan|desktop-capabilities`.
- Docs: `PHASE_12_IMPLEMENTATION.md`, ADR-0124+.

### 15.11 Multi-model conversation (Stage 1 / 1.5 / 2A / 2B / 2C)

- `ModelRouter.route_task` → `TaskRoute` (DETERMINISTIC / REALTIME_CONVERSATION / DEEP_REASONING).
- Texto producto: `jarvis-interactive --text` y `POST /v1/conversation/text` → `run_text_turn` → `MultiModelDispatcher`.
- PTT CURRENT: `run_turn` / `POST /v1/conversation/turn` → `AudioPipeline.push_to_talk` (Phase 10). **No** dispatcher.
- Voz Live (opt-in `gemini_live`): `RealtimeVoiceSession` + `POST /v1/conversation/live/*` — no es el harness 2B.
- PCM diagnóstico: `RealtimeAudioBridge` + `/v1/diagnostics/live-audio/*`.
- Backends: `CurrentTextSpeechBackend` (default), `FakeRealtimeConversationBackend`, `GeminiRealtimeConversationBackend`, `FakeDeepReasoningBackend`.
- `ToolIntentProposal` → Core `execute_tool_intent` / `submit_tool` con `registry.risk_map` → Policy/Broker; backends sin broker. Gemini **nunca** ejecuta tools.
- `PersonaProfile` + `ConversationContextBuilder`; episodic in-memory (metadatos, no transcript).
- Config: `JARVIS_CONVERSATION_BACKEND` (`current` | `fake_realtime` | `gemini_live`); `GEMINI_API_KEY` / `JARVIS_GEMINI_LIVE_MODEL`.
- Docs: `MULTI_MODEL_CONVERSATION_ARCHITECTURE.md`, ADR-0148–0155.

---

## 16. Layout del monorepo (objetivo)

```text
Jarvis/
├── apps/ui/                 # cliente TypeScript
├── services/core/           # jarvis-core
├── integrations/
│   ├── cursor/
│   ├── obsidian/
│   ├── graphify/
│   ├── browser/
│   ├── vision/
│   └── windows/
├── packages/
│   ├── contracts/           # schemas compartidos
│   └── config/
├── tests/
├── docs/
├── scripts/
└── data/                    # runtime local
```

En Fase 0 solo existen marcadores `.gitkeep`.

---

## 17. Manejo de errores (clases)

| Clase | Ejemplo | Política de retry |
|---|---|---|
| Validación | Ruta inválida | No |
| Contexto obsoleto | Hash/ventana cambió | No; reobservar |
| Transitorio | Cursor 429 | Backoff + idempotencyKey |
| Dependencia caída | Obsidian cerrado | Degradar / pausar integración |
| Permiso | Ventana elevada | Rechazar (L4 futuro) |
| Parcial | 3/5 archivos | Detener + ofrecer rollback |
| Ambigüedad | 2 ventanas iguales | Preguntar |
| Seguridad | Path escape | Bloquear + alertar auditoría |

---

## 18. Decisiones y alternativas

| Decisión | Justificación | Descartada |
|---|---|---|
| FastAPI + WS | Async nativo, tipado, loopback simple | gRPC obligatorio |
| Puerto `CodingAgentPort` | Aísla churn del SDK Cursor | Llamar SDK desde el router sin fachada |
| SQLite WAL | Un escritor, sin ops de servidor | Postgres desde el día 1 |
| IDs efímeros de ventana | Evita toctou por título | Enfocar por substring de título |
| Confirmación en core | Cursor ACP no cubre Windows | Confiar solo en permisos ACP |

### 18.1 Decisiones provisionales

- Electron vs Tauri.
- Adaptador Cursor in-process vs sidecar desde el MVP.
- Motor TTS concreto.

---

## 19. Riesgos y casos límite

| Riesgo | Mitigación |
|---|---|
| UI acoplada al core vía API laxa | Contratos versionados `/v1` + schemas |
| Deadlock audio↔policy | Cancelación prioritaria en cola de eventos |
| Doble ejecución por reintentos | `idempotencyKey` única por acción lógica |
| Contaminación de entorno Cursor | Env allowlist |
| Drift entre ARCHITECTURE y código | ACCEPTANCE_CRITERIA + revisión en PRs |

---

## 20. Dependencias documentales

- Depende de: PRODUCT_SPEC, PERMISSIONS, TOOL_CATALOG, MEMORY_POLICY.
- Alimenta: SECURITY_MODEL (controles concretos), ROADMAP (orden de módulos), ACCEPTANCE_CRITERIA.

---

## 21. Preguntas pendientes

1. ¿Named pipes en lugar de TCP loopback para endurecer el MVP?
2. ¿Un solo binario core+adapter o dos desde el inicio?
3. ¿Esquema exacto de migración SQLite (Alembic desde MVP o scripts SQL)?

---

## 22. Criterios de aprobación

- [ ] Las cinco responsabilidades están delimitadas.
- [ ] Diagramas de componentes y secuencia existen y son coherentes con PRODUCT_SPEC.
- [ ] Contratos ToolRequest/ToolReceipt/CodingAgentPort están especificados.
- [ ] Endpoints escuchan solo loopback.
- [ ] Jerarquía de automatización prohíbe visión/input fake en MVP.
- [ ] Modelo de datos cubre sesión, acción, confirmación, auditoría, undo, cursor_run, graph, note.

---

## 23. Historial

| Fecha | Cambio |
|---|---|
| 2026-08-06 | Creación inicial Fase 0 |
| 2026-08-07 | Fase 4 Windows control plane / UIA / volumen |
