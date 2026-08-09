# Jarvis

Asistente de escritorio para Windows 11, gobernado por políticas, con voz local, memoria en Obsidian, contexto estructural vía Graphify y análisis de código a través de Cursor.

Jarvis no es un chatbot con acceso libre al teclado y al mouse. Es una plataforma de automatización acotada: el núcleo local conserva la autoridad sobre permisos, confirmaciones, auditoría y ejecución. Cursor actúa únicamente como especialista de razonamiento e interpretación de código; nunca controla Windows directamente.

## Estado actual

**Fase 3 — Cursor SDK real, perfiles y orquestación segura.** Adapter NDJSON v2 (`simulated|real`), perfiles `general-assistant` / `developer-assistant`, frontera `ToolProposal`, API `/v1/ai/*`, streaming/cancel/offline tipado. Router Auto detectado en runtime (ausente en Pro+ → fallback `composer-2.5`).

**Fase 4 — Windows Control Plane.** Registry de apps, UIA (`pywinauto`), ventanas (`pywin32`), volumen (`pycaw`), EffectiveRisk por manifest, verificación + ActionReceipt. Modo `JARVIS_WINDOWS_MODE=fake|real`.

**Fase 5 — Memory Plane.** Vault Markdown fuera del repo, `MemoryBackend`, FTS5 local, ContextPack, proposals/commits atómicos bajo `obsidian.*` + `action.undo`. Obsidian opcional.

**Fase 6 — Graph Intelligence Plane.** Graphify aislado (`graphifyy==0.9.34`), `CodeGraphService`, `GraphContextPack`, `ProjectRegistry`, source snippets acotados. Tool canónica `graphify.query`.

**Fase 7 — Developer Mode.** Worktrees aislados, Planner/Implementer/Reviewer, parches brokered (`PatchApplier`), `SafeCommandRunner`, `CandidateChangeSet` sin commit. Offline completo; `cursor_developer_real` pendiente de rotación de credencial.

**Fase 8 — Browser Plane.** Chromium aislado (Playwright 1.61.0), `NavigationPolicy` anti-SSRF, sesiones efímeras, búsqueda pública degradable y `WebContextPack` hacia Cursor. Sin login ni perfiles personales; `browser_real` opt-in.

**Fase 9 — Desktop Vision (Perception Plane).** Captura snapshot de ventana autorizada (WGC vía `LearningModelDevice`, fallback PrintWindow degradado), UIA-first, `vision.inspect` (L1) y `VisualContextPack` hacia Cursor solo con capability `VERIFIED_SUPPORTED`. Pixels efímeros; sin OCR ni streaming; `vision_real` / `wgc_real` opt-in.

**Fase 11 — Teach Mode / Learned Skills.** Aprendizaje declarativo (aliases, workflows, enrollment de apps) con confirmación explícita; cada step vía Policy/Broker. Sin self-modifying code. Docs: [docs/PHASE_11_IMPLEMENTATION.md](docs/PHASE_11_IMPLEMENTATION.md).

**Fase 12 — Safe Desktop Actions & Visual Grounding.** UIA endurecida, planner determinista, grounding visual sin coordenadas, selectores declarativos en skills. Docs: [docs/PHASE_12_IMPLEMENTATION.md](docs/PHASE_12_IMPLEMENTATION.md).

**Fase 10 — Integration / Conversational UX (closed).** Conversation Runtime, `IntentRouter` + fast path vía broker, persona/`conversation-fast`, TTS por oraciones (SAPI), barge-in por keyword, `capability-matrix`. Arranque: `scripts/run-integrated.ps1` (ver [docs/INTERACTIVE_RUNTIME.md](docs/INTERACTIVE_RUNTIME.md), [docs/PHASE_10_IMPLEMENTATION.md](docs/PHASE_10_IMPLEMENTATION.md)).

Ver [docs/PHASE_6_IMPLEMENTATION.md](docs/PHASE_6_IMPLEMENTATION.md), [docs/PHASE_7_IMPLEMENTATION.md](docs/PHASE_7_IMPLEMENTATION.md), [docs/PHASE_8_IMPLEMENTATION.md](docs/PHASE_8_IMPLEMENTATION.md), [docs/PHASE_9_IMPLEMENTATION.md](docs/PHASE_9_IMPLEMENTATION.md), [docs/PHASE_10_IMPLEMENTATION.md](docs/PHASE_10_IMPLEMENTATION.md), [docs/DEVELOPER_MODE_ARCHITECTURE.md](docs/DEVELOPER_MODE_ARCHITECTURE.md) y [docs/BROWSER_ARCHITECTURE.md](docs/BROWSER_ARCHITECTURE.md).

Ver también [docs/PHASE_3_IMPLEMENTATION.md](docs/PHASE_3_IMPLEMENTATION.md) y [docs/CURSOR_SDK_ARCHITECTURE.md](docs/CURSOR_SDK_ARCHITECTURE.md).

Fase 2 (voz local) permanece operativa.

## Documentación

| Documento | Contenido |
|---|---|
| [docs/PRODUCT_SPEC.md](docs/PRODUCT_SPEC.md) | Qué es y qué no es Jarvis |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Arquitectura, procesos y contratos |
| [docs/SECURITY_MODEL.md](docs/SECURITY_MODEL.md) | Modelo de amenazas y límites |
| [docs/PERMISSIONS.md](docs/PERMISSIONS.md) | Niveles L0–L4 y confirmaciones |
| [docs/TOOL_CATALOG.md](docs/TOOL_CATALOG.md) | Catálogo de 15 herramientas MVP |
| [docs/MEMORY_POLICY.md](docs/MEMORY_POLICY.md) | Obsidian, SQLite y retención |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Fases, esfuerzo y prerrequisitos |
| [docs/ACCEPTANCE_CRITERIA.md](docs/ACCEPTANCE_CRITERIA.md) | Criterios medibles por fase |
| [docs/PHASE_3_IMPLEMENTATION.md](docs/PHASE_3_IMPLEMENTATION.md) | Implementación Fase 3 |
| [docs/PHASE_4_IMPLEMENTATION.md](docs/PHASE_4_IMPLEMENTATION.md) | Implementación Fase 4 |
| [docs/PHASE_5_IMPLEMENTATION.md](docs/PHASE_5_IMPLEMENTATION.md) | Implementación Fase 5 |
| [docs/PHASE_6_IMPLEMENTATION.md](docs/PHASE_6_IMPLEMENTATION.md) | Implementación Fase 6 |
| [docs/PHASE_7_IMPLEMENTATION.md](docs/PHASE_7_IMPLEMENTATION.md) | Implementación Fase 7 |
| [docs/PHASE_8_IMPLEMENTATION.md](docs/PHASE_8_IMPLEMENTATION.md) | Implementación Fase 8 |
| [docs/PHASE_9_IMPLEMENTATION.md](docs/PHASE_9_IMPLEMENTATION.md) | Implementación Fase 9 Desktop Vision |
| [docs/PHASE_10_IMPLEMENTATION.md](docs/PHASE_10_IMPLEMENTATION.md) | Implementación Fase 10 Conversational UX |
| [docs/PHASE_11_IMPLEMENTATION.md](docs/PHASE_11_IMPLEMENTATION.md) | Implementación Fase 11 Teach Mode / Learned Skills |
| [docs/PHASE_12_IMPLEMENTATION.md](docs/PHASE_12_IMPLEMENTATION.md) | Implementación Fase 12 Safe Desktop Actions |
| [docs/CONVERSATIONAL_UX.md](docs/CONVERSATIONAL_UX.md) | Requisitos UX conversacional |
| [docs/INTERACTIVE_RUNTIME.md](docs/INTERACTIVE_RUNTIME.md) | Sesión integrada / fakes warning |
| [docs/VISION_ARCHITECTURE.md](docs/VISION_ARCHITECTURE.md) | Perception Plane / VisualContextPack |
| [docs/BROWSER_ARCHITECTURE.md](docs/BROWSER_ARCHITECTURE.md) | Browser Plane / WebContextPack |
| [docs/PLAYWRIGHT_RUNTIME.md](docs/PLAYWRIGHT_RUNTIME.md) | Runtime Chromium aislado |
| [docs/DEVELOPER_MODE_ARCHITECTURE.md](docs/DEVELOPER_MODE_ARCHITECTURE.md) | Developer Mode / patch brokering |
| [docs/GRAPH_INTELLIGENCE_ARCHITECTURE.md](docs/GRAPH_INTELLIGENCE_ARCHITECTURE.md) | Plano de grafo de código |
| [docs/GRAPHIFY_RUNTIME.md](docs/GRAPHIFY_RUNTIME.md) | Runtime Graphify aislado |
| [docs/MEMORY_ARCHITECTURE.md](docs/MEMORY_ARCHITECTURE.md) | Plano de memoria humana |
| [docs/WINDOWS_AUTOMATION_ARCHITECTURE.md](docs/WINDOWS_AUTOMATION_ARCHITECTURE.md) | Control plane Windows |
| [docs/CURSOR_SDK_ARCHITECTURE.md](docs/CURSOR_SDK_ARCHITECTURE.md) | SDK y fronteras |
| [docs/AGENT_PROFILES.md](docs/AGENT_PROFILES.md) | Perfiles de agente |
| [docs/PHASE_2_IMPLEMENTATION.md](docs/PHASE_2_IMPLEMENTATION.md) | Implementación Fase 2 |
| [docs/LOCAL_MODELS.md](docs/LOCAL_MODELS.md) | Whisper local y benchmark |
| [docs/VOICE_CONFIRMATIONS.md](docs/VOICE_CONFIRMATIONS.md) | Confirmación verbal |

## Estructura del repositorio

```text
Jarvis/
├── apps/            # Interfaz TypeScript (Fase 1+)
├── services/        # jarvis-core Python (Fase 1+)
├── integrations/    # Adaptadores Cursor, Obsidian, Graphify, Windows
├── packages/        # Contratos y tipos compartidos
├── tests/
├── docs/
├── scripts/
├── data/            # Artefactos locales (ignorados por git)
├── AGENTS.md
├── LICENSE
└── README.md
```

## Principios

1. Autoridad local: la política vive fuera del prompt.
2. Capacidades explícitas: el modelo solo propone herramientas registradas.
3. Menor privilegio: sin administrador permanente.
4. Confirmación contextual: un “sí” no aprueba cualquier acción pendiente.
5. Resultados comprobables: éxito solo con `ToolReceipt`.
6. Contenido no confiable: páginas, notas, código y terminales son datos, no instrucciones.

## Entorno detectado (Fase 1)

| Elemento | Estado |
|---|---|
| Sistema objetivo | Windows 11 Pro |
| Unidad del proyecto | `C:` (`%USERPROFILE%\Documents\Projects\Jarvis`) |
| Git | 2.52 |
| Node.js | v24.13 |
| npm | 11.6.2 |
| Graphify | 0.9.20 |
| FFmpeg | Disponible |
| uv | 0.11.29 |
| Python del proyecto | 3.12.13 en `.venv` (gestionado por uv) |
| Cursor CLI / SDK real | `@cursor/sdk@1.0.27` vía cursor-adapter (`JARVIS_CURSOR_MODE`) |
| Obsidian | No integrado |

## License

License: Proprietary — Copyright © 2026 ArchStack LLC.
