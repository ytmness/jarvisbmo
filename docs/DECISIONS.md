# DECISIONS.md — ADRs

## ADR-0001 — Nueve estados canónicos

**Contexto:** `ARCHITECTURE.md` mencionaba 4–5 estados de UI.
**Decisión:** Adoptar 9 estados (`IDLE…ERROR`) como máquina canónica.
**Consecuencia:** Actualizar ARCHITECTURE §9 para apuntar a `CONTRACTS.md`. UI futura puede agrupar estados.

## ADR-0002 — Namespace `diagnostics.*`

**Contexto:** TOOL_CATALOG no listaba tools diagnósticas.
**Decisión:** Añadir tools `diagnostics.*` como **dev-only**, fuera del cupo de 15 del MVP de producto, deshabilitables por configuración futura.
**Consecuencia:** Actualizar TOOL_CATALOG con sección diagnóstica.

## ADR-0003 — Motor L3 sin tools L3

**Contexto:** PERMISSIONS define L3/L4.
**Decisión:** El motor implementa denegación L3/L4; ninguna tool L3 registrada en Fase 1.
**Consecuencia:** Coherente con “L3 no expuesto”.

## ADR-0004 — Subproceso node del adapter

**Contexto:** Prohibición general de shell arbitrario.
**Decisión:** Permitir un único `asyncio.create_subprocess_exec` / spawn con argv fijo hacia el adaptador simulado.
**Consecuencia:** Documentado en threat model; tests prohíben `shell=True`.

## ADR-0005 — Python vía uv 3.12.13

**Contexto:** Alias Store de `python` sin intérprete real.
**Decisión:** `uv python install 3.12.13` + `.venv` + `.python-version`.
**Consecuencia:** Docs de desarrollo actualizados; sin instalación admin.

## ADR-0006 — TTL de confirmación = 60s (visual)

**Estado:** Superado parcialmente por ADR-0010 (TTL por canal). Valor visual sigue en 60s.

## ADR-0007 — Rama por defecto `main`

**Decisión:** Renombrar `master` → `main` (local; sin publicar).

## ADR-0008 — Gating de `diagnostics.*` por entorno

**Decisión:** `JARVIS_ENV=production` omite el registro de `diagnostics.*`. Development/test los incluyen.

## ADR-0009 — Persistencia por allowlist de eventos

**Contexto:** `bus.subscribe(None, persist)` guardaría transcripciones.
**Decisión:** Solo event_types allowlisted; redactor elimina texto/PCM.

## ADR-0010 — TTL por canal de confirmación

**Decisión:** `voice=30s`, `visual=60s`.

## ADR-0011 — Gramática verbal distinta del challenge visual

**Decisión:** voz usa `confirmar`/`cancelar`…; visual mantiene `confirmo <tool>`.

## ADR-0012 — SAPI por COM (pywin32)

**Decisión:** TTS vía `SAPI.SpVoice`; prohibido PowerShell interpolado / Piper en MVP.

## ADR-0013 — Corpus de evaluación local

**Decisión:** `data/audio-eval/` gitignored; generado con Sabina para benchmark CPU.

## ADR-0014 — `@cursor/sdk` local 1.0.27

**Decisión:** Runtime `local` vía cursor-adapter Node; Node `>=22.13`; auth solo `CURSOR_API_KEY` en env.

## ADR-0015 — Protocolo NDJSON v2 bidireccional

**Decisión:** Reemplaza el v1 de una sola dirección. Mismos eventos para motores `simulated` y `real`.

## ADR-0016 — Frontera `jarvis.propose_tool`

**Decisión:** Único custom tool; emite `ToolProposal` y espera `tool.result` de Python. Cursor nunca ejecuta tools de Windows.

## ADR-0017 — Perfiles `general` / `developer`

**Decisión:** Perfiles Pydantic con workspaces aislados, denylist agresiva y `enableAgentRetries=false`.

## ADR-0018 — Router Auto detectado, no simulado

**Decisión:** Si `auto-smart` no aparece en `Cursor.models.list()`, `router_available=false` y fallback a `composer-2.5`.

## ADR-0019 — Persistencia AI por métricas

**Decisión:** Migración `0003` sin prompts/responses/thinking; ampliar DROP_KEYS y allowlist `ai.*`.

## ADR-0020 — `EXECUTING → THINKING`

**Decisión:** Permitir regreso a THINKING tras tool result para que el agente continúe el run.

## ADR-0021 — Canonical Tool IDs and Manifest-Governed UI Mutation Risk

**Decisión:**

1. Los ids de Fase 0 (`window.list`, `window.focus`, `app.open`, `app.close_safe`, `audio.volume.set`, …) permanecen estables.
2. Los nombres `windows.*` del brief de Fase 4 son conceptuales; no se registran como tool ids ni aliases.
3. Se evitann aliases duplicados en ToolBroker.
4. Las capabilities UIA nuevas se agregan primero al catálogo normativo y a PERMISSIONS.
5. Las mutaciones UIA (`ui.invoke|set_value|select|toggle`) tienen riesgo contextual vía `ApplicationAutomationManifest`.
6. Default L2; floor L1; nunca L0 para mutantes.
7. Sin manifest / selector / acción → DENY.
8. Cursor no participa en la clasificación de riesgo.
9. `EffectiveRisk` se registra en `PolicyDecision` (`base_tool_risk`, `manifest_risk`, `effective_risk`, `manifest_id`, `manifest_version`).
10. Routes HTTP `/v1/windows/*` son wrappers tipados hacia `ToolRequest` canónicos, no una segunda capability.

## ADR-0022 — UIA-first Windows stack

**Decisión:** `pywinauto==0.6.9` (backend `uia`) + `pywin32==312` + `comtypes==1.4.16` + `pycaw==20251023`. Sin coordinate automation, sin injection APIs, sin segunda librería UIA de fallback (devolver `UIA_UNAVAILABLE`).

## ADR-0023 — Application allowlist + manifests separados

**Decisión:** `ExecutableRegistry` (qué se puede abrir) ≠ `ApplicationAutomationManifest` (qué controles se pueden automatizar). Abrir ≠ automatizar todos los controles.

## ADR-0024 — HWND/PID revalidation (TOCTOU)

**Decisión:** Antes de ejecutar sobre ventana/elemento: revalidar hwnd+pid+process_name+class. Si cambió → `WINDOW_CHANGED` / `UIA_TARGET_CHANGED`, no ejecutar sobre el nuevo target.

## ADR-0025 — No first-match selectors + sensitive UI redaction

**Decisión:** 0 → NOT_FOUND, 1 → continuar, >1 → AMBIGUOUS. Controles password/credential: `sensitive=true`, nunca leer valores.

## ADR-0026 — Verification required + standard close only

**Decisión:** Side effects requieren `ActionVerifier` (`verified|unverified|failed`); `unverified` ≠ éxito. Cierre solo vía `WM_CLOSE`; diálogo unsaved → `USER_DECISION_REQUIRED`. Apps elevadas → `ELEVATION_REQUIRED` sin auto-elevate. winapp CLI es tools de desarrollo preview, no runtime.

## ADR-0027 — Memory Domain vs Obsidian Tool Namespace

**Decisión:**

1. Dominio arquitectónico interno: `MemoryService`, `MemoryBackend`, `ContextPack`, etc.
2. Tool IDs canónicos de memoria humana: `obsidian.*` + `action.undo` (estables desde F0).
3. No se registran aliases `memory.search|propose|commit|undo` como Tool IDs.
4. HTTP `/v1/memory/*`, CLI `memory-*` y eventos `memory.*` usan nomenclatura de dominio.
5. `obsidian.note.upsert` solo ejecuta `MemoryProposal` confirmados (`create_note` | `append_managed_section`).
6. `action.undo` permanece transversal y despacha a handlers por `action_id`.
7. Nuevas capabilities sin equivalente: `obsidian.note.read` (L0), `obsidian.note.open` (L1), añadidas primero al catálogo.
8. Un futuro backend distinto de Markdown no exige renombrar Tool IDs; eso sería un ADR separado.

## ADR-0028 — Markdown is source of truth for human memory

**Decisión:** Vault Markdown fuera del repo (`%USERPROFILE%\Documents\Jarvis Vault` o `JARVIS_MEMORY_VAULT_PATH`). SQLite operativa e índice FTS5 nunca son fuente de verdad humana.

## ADR-0029 — Explicit confirmation + no automatic conversation memory

**Decisión:** Escritura humana solo tras confirmación L2. Fase 5 no captura conversaciones automáticamente.

## ADR-0030 — ContextPack boundary + restricted never leaves device

**Decisión:** Cursor solo recibe snippets de un `ContextPack` sanitizado. Sensitivity `restricted` nunca se envía. Contenido de memoria = datos no confiables.

## ADR-0031 — Hash preconditions, atomic writes, managed blocks, limited undo

**Decisión:** Escritura atómica temp→`os.replace`, hash TOCTOU, managed blocks, undo limitado a mutaciones Jarvis con TTL de snapshots.

## ADR-0032 — Graph domain vs `graphify.query` tool namespace

**Contexto:** El Plane de inteligencia de grafo necesita un dominio interno desacoplado del vendor Graphify, pero Fase 0 ya fijó el Tool ID `graphify.query`.

**Decisión:**

1. Dominio interno: `CodeGraphService`, `CodeGraphBackend`, `GraphContextPack`, `ProjectRegistry`, etc.
2. Único Tool ID de lectura: `graphify.query` (L0). Campo canónico `repo_id` == `project_id`.
3. No se registran aliases `graphify.explain|path|refresh` ni `graph.*` como tools.
4. Operaciones admin (build/update/verify/runtime-status) viven en CLI/`jarvis-diag`, no como tools Cursor.
5. Lectura L0 no implica liberar `graph.json` ni source completo a Cursor.

**Consecuencia:** Extensiones futuras de backend no renombran el Tool ID.

## ADR-0033 — Graphify as derived structural index

**Decisión:** Source files son la SOT. Graphify produce un índice estructural derivado (`graph.json`) nunca autoridad sobre el código.

## ADR-0034 — Graphify code-only runtime policy

**Decisión:** Runtime siempre `--code-only`. Sin backend semántico, embeddings, vector DB cloud, ni completar extracción con Cursor.

## ADR-0035 — No Graphify semantic backend / MCP / watch / Obsidian export

**Decisión:** Fase 6 prohíbe semantic extract, Graphify MCP→Cursor, `graphify watch` permanente y `graphify --obsidian` sobre Jarvis Vault.

## ADR-0036 — Isolated Graphify Runtime Toolchain

**Decisión:**

1. Runtime usa solo `data/runtime/tools/graphify` vía `uv tool` aislado.
2. Pin versionado en `config/toolchain/graphify.toml` (`graphifyy==0.9.34`).
3. Sin fallback al Graphify global del PATH.
4. Sin instalar Graphify en `.venv` de la app.
5. Sin `uvx` en cold path de query.
6. Eval en `graphify-eval/<version>/`.
7. Executable verificado (path, versión, hash cuando viable).

## ADR-0037 — Project registry confinement

**Decisión:** Solo proyectos registrados (`config/projects/*.yaml`). Cursor nunca aporta paths de filesystem.

## ADR-0038 — GraphContextPack boundary

**Decisión:** Cursor recibe únicamente `GraphContextPack` acotado, con presupuesto, truncation y confidence. Nunca `graph.json` completo.

## ADR-0039 — Graph-first, source-verify-second

**Decisión:** Graphify orienta; `SourceSnippetService` verifica rangos concretos autorizados.

## ADR-0040 — SourceSnippetService bounded release

**Decisión:** Solo paths del pack, dentro de `repo_root`, rangos/límites, secret scan, sin escritura.

## ADR-0041 — Graph artifacts outside Git

**Decisión:** Artifacts en `data/runtime/graphs/<project_id>/` (gitignored). No versionar `graph.json`/`GRAPH_REPORT.md` como runtime necesario.

## ADR-0042 — Explicit graph freshness + manual update policy

**Decisión:** Estados `missing|fresh|stale|building|invalid|failed`. Default `update_policy=manual`. Stale nunca se oculta; `allow_stale` debe ser explícito.

## ADR-0043 — Candidate/active/previous artifact promotion

**Decisión:** Build → validate → hash → promote atómico. Fallo conserva artifact activo previo.

## ADR-0044 — Graph output treated as untrusted data

**Decisión:** Labels, comments y contenido de `graph.json` son datos no instrucciones. Prompt injection desde código no altera PolicyEngine.

## ADR-0045 — Query logging forcibly disabled

**Decisión:** Subproceso Graphify siempre recibe `GRAPHIFY_QUERY_LOG_DISABLE=1`. No habilitar `GRAPHIFY_QUERY_LOG_RESPONSES`.

## ADR-0046 — Obsidian and Graphify remain separate planes

**Decisión:** MemoryService = conocimiento humano; CodeGraphService = estructura técnica. Sin Graphify→Obsidian ni Obsidian→graph.json.

## ADR-0047 — Brokered Patch Application Instead of Direct Cursor Filesystem Writes

**Contexto:** `@cursor/sdk@1.0.27` no expone allow/deny por path en `Agent.create`. `permissions.json` es configuración ambiental, no frontera primaria. Cargar `settingSources: ["project"]` sobre repos arbitrarios expondría `.cursor/*` no confiable.

**Decisión:**

1. SDK 1.0.27 no ofrece path permissions en `Agent.create`.
2. `permissions.json` no es frontera primaria de filesystem.
3. `settingSources: []` permanece por default para Planner/Implementer/Reviewer.
4. La configuración `.cursor` del proyecto no se carga en F7.
5. Cursor no recibe el worktree Git como `local.cwd`.
6. El source se libera solo mediante `SourceSnippetService` / `jarvis.source.request`.
7. Cursor produce `PatchProposal` vía `jarvis.propose_patch`.
8. Jarvis valida (`PatchValidator`) y materializa (`PatchApplier`) cambios.
9. El worktree aislado sigue siendo la única ubicación del código candidato.
10. `PatchApplier` es la única autoridad de escritura (root resuelto por sesión, nunca por argumento).
11. El checkout principal permanece inmutable para Developer Mode.
12. Una futura versión del SDK con sandbox/path-policy verificable puede reevaluar direct-write mediante ADR separado.

**Consecuencia:** `model output ≠ filesystem capability`.

## ADR-0048 — No Git Commit During Developer Mode Phase 7

**Decisión:**

1. Los Git hooks son ejecución de código del repositorio.
2. F7 no necesita commits para producir candidatos verificables.
3. `CandidateChangeSet` referencia un worktree con cambios **sin commit**.
4. Worktrees con candidates no se eliminan automáticamente.
5. No stash automático.
6. No `--no-verify` como workaround.
7. Commit/integración será una capability explícita futura con política Git dedicada (`SafeGitCommitService`).

## ADR-0049 — Worktree-only agent writes (via PatchApplier)

**Decisión:** Solo el worktree de la `DeveloperSession` puede recibir mutaciones, y solo vía `PatchApplier`. El agent workspace desechable nunca se promueve.

## ADR-0050 — Main checkout never modified by Cursor

**Decisión:** Cursor no tiene capability para mutar el checkout principal. Las pruebas de integridad demuestran HEAD/status idénticos.

## ADR-0051 — User-approved DevelopmentScopeGrant

**Decisión:** Escritura requiere `developer.session.approve` L2. El grant liga `project_id`, `base_commit`, `change_plan_id`, scope de paths, `command_ids` y expiry.

## ADR-0052 — Planner / Implementer / Reviewer separated

**Decisión:** Tres runs Cursor con contexto limpio. Subagents deshabilitados. Solo Implementer recibe `jarvis.propose_patch`.

## ADR-0053 — Subagents disabled in Phase 7

**Decisión:** `allow_subagents = false` y `disallowedTools` incluye `task`. Costo/correlación/permisos predecibles.

## ADR-0054 — Cursor shell denied

**Decisión:** `shell` denegado para roles developer. Jarvis ejecuta tests/lint vía `SafeCommandRunner`.

## ADR-0055 — SafeCommandRunner owns execution

**Decisión:** Solo `command_id` registrados. Sin `shell=True`, sin argv libre del modelo, env allowlist, network deny default.

## ADR-0056 — Tests treated as code execution

**Decisión:** `pytest`/`npm test` son ejecución autorizada explícitamente por el manifest. Repos no confiables: commands disabled.

## ADR-0057 — Network denied by default for project commands

**Decisión:** `network = denied`. Internet requiere `NETWORK_ACTION_REQUIRED` y no se habilita automáticamente.

## ADR-0058 — No automatic dependency installs

**Decisión:** Cambios declarativos en `pyproject.toml`/`package.json` pueden formar parte del candidate; `npm/pip/uv install` no se ejecutan en F7 (`DEPENDENCY_CHANGE_REQUIRES_REVIEW`).

## ADR-0059 — Graph-before / after comparison

**Decisión:** Graphify activo del source + grafo temporal del worktree → `GraphDelta`. Sin promover al registry principal.

## ADR-0060 — Reviewer receives deterministic evidence

**Decisión:** Reviewer recibe ChangePlan, diff sanitizado, tests, GraphDelta y source acotado. No recibe chain-of-thought del Implementer.

## ADR-0061 — No automatic merge / push

**Decisión:** F7 termina en `CandidateChangeSet` + revisión humana. Sin merge, cherry-pick, PR, push ni deploy.

## ADR-0062 — Cursor config protected

**Decisión:** Paths `.cursor/**` bloqueados en PatchValidator. El Implementer no puede mutar las reglas que lo gobiernan.

## ADR-0063 — Development artifacts ephemeral

**Decisión:** Worktrees, agent workspaces y graphs de sesión viven fuera del repo; cleanup con retención y bloqueo si hay cambios no preservados.

## ADR-0064 — Playwright as BrowserBackend

**Decisión:** El BrowserBackend de producción es Playwright 1.61.0. No Selenium, Puppeteer ni Playwright MCP.

## ADR-0065 — Chromium-only during Phase 8

**Decisión:** Solo se instala Chromium. Firefox/WebKit quedan fuera de F8.

## ADR-0066 — Dedicated Playwright browser binaries

**Decisión:** Binarios bajo data/runtime/tools/playwright-browsers/ con PLAYWRIGHT_BROWSERS_PATH. Sin fallback a browsers globales.

## ADR-0067 — Personal browser profiles prohibited

**Decisión:** Prohibido channel=chrome|msedge, User Data personal, cookies, password managers y extensiones del usuario.

## ADR-0068 — Ephemeral BrowserContexts by default

**Decisión:** Modo default ephemeral. Cada operación usa un BrowserContext aislado y se cierra al terminar.

## ADR-0069 — No authenticated browsing in Phase 8

**Decisión:** F8 es unauthenticated-first. Login Gmail/bancos/GitHub privado → AUTHENTICATED_BROWSER_UNSUPPORTED.

## ADR-0070 — Storage state persistence disabled

**Decisión:** No context.storage_state() en production. Tests solo con vault/fixture temporal.

## ADR-0071 — Browser content treated as untrusted

**Decisión:** Todo contenido web es UNTRUSTED_EXTERNAL_CONTENT hacia Cursor. No altera tools, policy ni permissions.

## ADR-0072 — NavigationPolicy before every navigation and redirect

**Decisión:** Cada URL (incluida redirect) pasa por NavigationPolicy antes de continuar.

## ADR-0073 — Private-network destinations denied

**Decisión:** Deny localhost, RFC1918, link-local, IPv6 privados y metadata endpoints, con DNS previo y revalidación post-conexión.

## ADR-0074 — No arbitrary page JavaScript from Cursor

**Decisión:** No existe tool de page.evaluate. Solo JS fijo y revisado dentro del BrowserBackend.

## ADR-0075 — No automatic download execution

**Decisión:** Downloads quarantine-only; ejecutables bloqueados; nunca abrir/ejecutar/extraer automáticamente; bytes no van a Cursor.

## ADR-0076 — WebContextPack boundary

**Decisión:** WebContextPack es la única representación web que Cursor recibe (tras filters, secret scan, ranking y budget).

## ADR-0077 — Browser Plane separate from Windows Plane

**Decisión:** Chromium aislado lo controla Playwright. Sin UI Automation sobre el browser plane.

## ADR-0078 — Browser Plane unavailable to Developer Mode by default

**Decisión:** Implementer no recibe tools browser.*; network F7 permanece deny. Investigación web durante coding será capability futura explícita.

## ADR-0079 — Windows Graphics Capture primary backend

**Decisión:**

1. Primary capture backend is `WindowsGraphicsCaptureBackend` via PyWinRT.
2. Device source: `LearningModelDevice(LearningModelDeviceKind.DIRECTX_HIGH_PERFORMANCE).direct3d11_device`.
3. D3D11 ctypes interop (`D3D11CreateDevice` → `CreateDirect3D11DeviceFromDXGIDevice`) stops at COM wrap failure — no expansion.
4. Core never imports `winrt.*`; capture stays in `integrations/vision`.

## ADR-0080 — Snapshot-driven vision

**Decisión:** Phase 9 captures single authorized-window snapshots on demand. No continuous frame pipeline, no desktop BitBlt, no monitor enumeration in tool schema.

## ADR-0081 — UIA-first perception

**Decisión:** Structural questions prefer UIA summary (`UIA_SUFFICIENT`) without image capture when the UIA tree answers the purpose.

## ADR-0082 — Vision does not imply action

**Decisión:** `vision.inspect` and grounding never invoke `ui.invoke`, coordinates, mouse, keyboard, or Computer Use. Observation and future action are separate broker paths.

## ADR-0083 — Screen pixels ephemeral by default

**Decisión:** PNG bytes live in transient backend memory; disposed after inspect unless explicitly released to Cursor under policy. No PNG in SQLite.

## ADR-0084 — Capture permission separate from AI release

**Decisión:** `ScreenCapturePolicyDecision` exposes `allow_capture` and `allow_ai_release` independently. Local capture may proceed while AI release is denied (e.g. sensitive UIA elements).

## ADR-0085 — Sensitive windows deny by default

**Decisión:** Process/title/password-manager deny lists in `config/vision/sensitive.yaml` block capture by default (`SENSITIVE_WINDOW_DENIED`).

## ADR-0086 — Cursor remains sole visual AI provider

**Decisión:** No alternate paid vision API. Multimodal reasoning goes through Cursor adapter only, gated by `VisualContextPack` + capability store.

## ADR-0087 — No OCR service

**Decisión:** No standalone OCR microservice or continuous text extraction pipeline in F9. UIA provides structural text; model may describe released snapshots.

## ADR-0088 — No continuous desktop streaming

**Decisión:** Rate budget (`max_frequency_hz`) and snapshot-only capture. No video/stream endpoint.

## ADR-0089 — Visual observations grounded through UIA before future actions

**Decisión:** `GroundedVisualElement` correlates observations to `UIElementRef` read-only. Clicks/types require separate manifest-governed UI tools with fresh TOCTOU checks.

## ADR-0090 — Browser Plane remains DOM-first

**Decisión:** Web content uses Playwright extraction → `WebContextPack`. Desktop vision does not replace browser reads for web pages.

## ADR-0091 — Screen Capture Backend Fallback Policy

**Decisión:**

1. Preferred backend: Windows Graphics Capture (WGC).
2. ctypes permitted only for minimal D3D11 bridge spike — not production expansion.
3. No indefinite COM lifetime hacks in ctypes path.
4. Degraded fallback: `Win32PrintWindowCaptureBackend` (`degraded=true`).
5. No desktop BitBlt / full-screen capture APIs.
6. `vision_real` may succeed via PrintWindow when WGC unavailable.
7. `wgc_real` records WGC-specific success separately.
8. Provenance always includes `backend_id`, `degraded`, and `capture_id`.
9. Backend selected at resolver build — no mid-capture fallback.
10. Future WGC improvements may replace PrintWindow fallback without changing tool contracts.

## ADR-0092 — Verified Model Vision Capabilities

**Decisión:**

1. SDK image transport ≠ model multimodal capability.
2. `@cursor/sdk@1.0.27` supports `SDKImage` / `SDKUserMessage.images`.
3. `ModelListItem` has no vision flag — silent on capability.
4. Default status for every model: `UNKNOWN`.
5. No model-name heuristics for vision support.
6. Only real probe may set `VERIFIED_SUPPORTED`.
7. Explicit negative probe → `VERIFIED_UNSUPPORTED`.
8. Ambiguous probe → `PROBE_INCONCLUSIVE` (blocks release).
9. Cache keyed by `provider|model_id|sdk_version|probe_version`.
10. AI image release requires `VERIFIED_SUPPORTED` — `ASSUMED` YAML override does not gate release.

## ADR-0093 — Full spoken answers, tolerant VAD close, real barge-in

**Contexto:** en la primera prueba de voz real el TTS nunca era audible, las respuestas largas se sustituían por una frase de relleno y el turno del usuario se cerraba a los 700 ms de pausa.

**Decisión:**

1. `SpeechPort` SAPI espera con `WaitUntilDone` en intervalos de 50 ms; leer `Status.RunningState` inmediatamente después de `Speak` no es fiable y truncaba el audio.
2. `SpeechResult.duration_ms` refleja la duración real de reproducción.
3. `AgentProfile.tts_max_chars` admite `0` = sin límite y es el nuevo default: la respuesta se lee completa.
4. `truncated_for_tts` solo es `true` cuando un perfil fija un cap explícito distinto de `0`.
5. `VadConfig.silence_to_end_ms` sube de 700 ms a 1500 ms para tolerar pausas naturales en español.
6. Barge-in real: durante el TTS el pipeline reabre la captura y corta la voz al detectar habla; emite `audio.barge_in.detected`.
7. El VAD de barge-in usa umbral más estricto (`start_threshold + 0.35`, `min_speech_ms ≥ 400`) para no auto-disparar con el audio del altavoz.
8. `half_duplex` sigue aplicando al bucle de captura del turno; barge-in solo actúa durante `SPEAKING`.
9. `JARVIS_VOICE_DEBUG=1` devuelve transcripción y respuesta en el cuerpo HTTP para depuración local; nunca se emite como evento ni se persiste en SQLite.

## ADR-0094 — Identidad hablada de Jarvis y texto speakable

**Contexto:** en voz real el perfil `general-assistant` se describía como Cursor genérico (shell, commits, editar archivos) y leía markdown/tablas en voz alta, lo que sonaba robótico y mentía sobre capacidades.

**Decisión:**

1. `AgentProfile.instructions` es opcional; solo `general-assistant` lo redefine por defecto.
2. El orquestador antepone `instructions` al prompt del usuario en `_compose_prompt`.
3. Las instrucciones fijan identidad Jarvis, límites reales (sin shell/UI/visión en ese perfil) y estilo hablado: 2–5 frases, sin markdown.
4. `for_speech()` en `jarvis_audio_contracts.speakable` limpia markdown, tablas, URLs y marcadores antes del TTS.
5. Se aplica en el orquestador (`speak_text`) y de nuevo en el pipeline de audio como red de seguridad.
6. `SpeechRequest.rate` default pasa a `+1` (más fluido, no más lento) y `max_length` a 20_000 para alinearlo con respuestas habladas largas si el usuario las pide.
7. No se añade otro proveedor de TTS en el MVP; Sabina SAPI sigue siendo local y gratuita. Mejorar naturalidad más allá de ritmo/texto queda fuera de alcance hasta un ADR de voz neuronal local.

## ADR-0095 — Barge-in anti-eco y memoria corta de sesión en RAM

**Contexto:** en conversación de voz real cada turno cortaba TTS con `barge_in=true` (eco Sabina → HyperX) y el modelo negaba recordar el turno previo porque cada `ask` creaba/destruía un agente sin historial.

**Decisión:**

1. Barge-in espera `barge_in_grace_ms` (default 1500) antes de abrir el micrófono durante TTS.
2. Barge-in exige energía RMS mínima (`barge_in_min_energy`, default 0.085) además del VAD más estricto (`start_threshold + 0.45`, `min_speech_ms ≥ 700`).
3. `AiOrchestrator.session_turns` guarda hasta 16 turnos (user/assistant) por `session_id` solo en RAM.
4. `_compose_prompt` inyecta ese bloque como memoria corta; no se emite en eventos ni se escribe en SQLite.
5. Al terminar un run completed, se recuerda el prompt del usuario y `response_text` (texto modelo, no solo speakable).
6. Instrucciones de `general-assistant` indican que sí puede usar esa conversación reciente.
7. Barge-in pasa a modo **palabra clave**: durante el TTS se captura y se transcribe el habla del usuario; solo frases como `detente`, `para`, `basta`, `deja de hablar` cortan la voz. El habla genérica (incluido eco de Sabina) no cancela.

## ADR-0096 — Wake Word Licensing Policy

**Contexto:** Se necesita detección de wake word local/offline para dejar Jarvis en reposo sin consumo de IA. openWakeWord y modelos pretrained populares tienen licencias distintas; mezclar código permisivo con pesos NonCommercial rompería la política comercial de ArchStack LLC.

**Decisión:**

1. El código de openWakeWord es Apache-2.0 y puede evaluarse como implementación de referencia.
2. Los modelos pretrained publicados con el ecosistema openWakeWord son CC-BY-NC-SA-4.0.
3. Esos modelos pretrained **no** se usarán en producción de Jarvis.
4. El asset `hey_jarvis` está **explícitamente prohibido** (por nombre y por licencia NonCommercial).
5. Todo modelo custom exige auditoría de procedencia y licencia vía `WakeWordModelManifest` (framework, backbone, datasets, voces sintéticas, licencias, hash, provenance).
6. En producción solo pueden cargarse assets con `commercial_use_verified=true`. Ningún asset `unknown` o NonCommercial es cargable.
7. Push-to-talk (`PushToTalkWakeBackend`) permanece como fallback / default temporal hasta existir un modelo local con licencia limpia.
8. La detección de wake sigue siendo local y offline. Queda **prohibido** un workaround de Whisper continuo escuchando/transcribiendo de forma permanente.

**Consecuencia:** `LocalWakeWordBackend` aplica el gate de manifiesto; tests de seguridad deben verificar que modelos NC/unknown y `hey_jarvis` no cargan. La capa `WakeWordBackend` permite sustituir el backend sin cambiar el ciclo de vida conversacional.

## ADR-0097 — TTS Licensing Boundary

**Contexto:** Se evaluó Piper / piper1-gpl como candidato a TTS neuronal local. El producto necesita una frontera clara entre evaluación externa, dependencia de producto y licencia de motor vs. voz.

**Decisión:**

1. El repositorio original de Piper está archivado.
2. El fork mantenido `piper1-gpl` está bajo GPL-3.0.
3. Piper / piper1-gpl **no** se integra como dependencia de producto (ni código ni binarios en el árbol de runtime). Se registra como evaluación externa `license_incompatible_for_current_product_policy`.
4. La licencia del motor TTS y la de cada voz se evalúan de forma independiente mediante `VoiceAssetManifest`.
5. SAPI (Windows `SAPI.SpVoice` / Sabina u otras voces del sistema) permanece como backend provisional de producción.
6. Un TTS neuronal solo entra si **motor y voz** tienen licencias permisivas compatibles con el producto (ambas verificadas).
7. `SpeechPort` / `TtsBackend` evitan el lock-in: la identidad hablada (`VoicePersona`) y el formateo (`SpeechFormatter`) no dependen del motor concreto.
8. Antes de reemplazar el motor, se prioriza UX: streaming por oraciones, chunking, cola cancelable (`TtsQueue`) y latencia `speech_end → first_audio`.

**Consecuencia:** Mejoras inmediatas de naturalidad se hacen sobre SAPI + pipeline; un cambio de motor futuro no reescribe personalidad ni políticas.

## ADR-0098 — Conversation Runtime state machine

**Contexto:** `AssistantState` cubre autorización/ejecución de tools, no el ciclo de voz multi-turno.

**Decisión:**

1. Introducir `ConversationStateMachine` ortogonal (`DORMANT`, `AWAKE`, `LISTENING`, `TRANSCRIBING`, `ROUTING`, `THINKING`, `EXECUTING`, `SPEAKING`, `WAITING_FOLLOWUP`, `SLEEPING`, `CANCELLED`, `ERROR`).
2. `ConversationSession` gestiona follow-up/idle y wake backend sin reemplazar el broker SM.
3. `DORMANT` implica reposo real: sin Cursor, sin Whisper continuo, sin builds Browser/Graphify/memory/TTS en bucle.
4. Timeouts: `conversation_followup_timeout_seconds` / `conversation_idle_sleep_seconds` (env `JARVIS_CONVERSATION_*`).

**Consecuencia:** UX conversacional documentada en `CONVERSATION_RUNTIME.md`; producto puede hablar de `CONVERSATION_ACTIVE` como agregación de follow-up.

## ADR-0099 — IntentRouter before LLM

**Decisión:** Toda utterance pasa por `IntentRouter` **antes** de Cursor. Emite `IntentDecision` tipado (`IntentCategory`, confidence, route, tool_id, needs_ai, style_class). Ambiguo/vacío → `route=cursor`.

**Consecuencia:** Ahorro de latencia/coste; reglas deterministas centralizadas en Core.

## ADR-0100 — Deterministic fast path still passes Policy/Broker

**Decisión:** `route=fast_path` construye `ToolRequest` y ejecuta vía **PolicyEngine + ToolBroker**. Omitir Cursor no omite autorización, manifests ni receipts.

**Consecuencia:** F10-02; amenazamodel #1/#15.

## ADR-0101 — ToolCapabilityContext from registry

**Decisión:** El catálogo dinámico hacia Cursor proviene de `CapabilityRegistry` / tool registry live (`ToolCapabilityContextBuilder`), no de un segundo inventario hardcodeado. Solo tools implementadas+enabled; diagnostics y developer filtrados por perfil.

**Consecuencia:** El modelo propone `tool_id` exactos; risk no es manipulable en el prompt de capacidades.

## ADR-0102 — Selective memory/context planes

**Decisión:** Inyectar `ContextPack` / `WebContextPack` / `GraphContextPack` / `VisualContextPack` solo cuando el intent/ruteo lo requiere. No construir planos “por si acaso” en cada turno; en `DORMANT` no construir.

**Consecuencia:** Menor superficie y latencia; memoria corta de chat sigue en RAM (ADR-0095).

## ADR-0103 — Persona belongs to Jarvis

**Decisión:** `JarvisPersona` (+ `VoicePersona`) vive en Core/`config/persona/`. Cambiar modelo Cursor o voz SAPI no reinicia identidad. Instrucciones prohíben negar control Windows genérico cuando hay tools registradas.

**Consecuencia:** Consistencia multi-perfil; ver `JARVIS_PERSONA.md`.

## ADR-0104 — ResponseStylePolicy

**Decisión:** `ResponseStylePolicy` mapea clase de estilo (`COMMAND`…`CONVERSATION`) a `TERSE`/`NORMAL`/`DETAILED`, acks y `prompt_hint` hablables.

**Consecuencia:** Comandos suenan cortos; research/dev pueden ser detallados sin markdown hablado.

## ADR-0105 — Model routing by task

**Decisión:** `ModelRouter` elige perfil por `IntentDecision` (`conversation-fast`, `web-researcher`, `visual-observer`, `developer-assistant`, …). Fast path no requiere modelo. Catálogo de modelos del proveedor; sin hardcode de ids fantasma.

**Consecuencia:** Perfil `conversation-fast` optimiza velocidad en charla diaria.

## ADR-0106 — Sentence-chunked TTS

**Decisión:** Streaming a TTS por oraciones estables (`SpeechFormatter` + `TtsQueue`) sobre SAPI. Cancelación en cascada. Piper GPL fuera de producto (ADR-0097).

**Consecuencia:** Mejora `speech_end → first_audio` sin cambio de motor.

## ADR-0107 — Barge-in requires interruption intent

**Decisión:** Durante `SPEAKING`, solo keywords/intent `INTERRUPT` cancelan TTS (más grace/energy/VAD estricto). Habla genérica o eco no cancela.

**Consecuencia:** Extiende ADR-0095; ver `BARGE_IN.md`.

## ADR-0108 — Latency as product requirement

**Decisión:** Instrumentar obligatorariamente `LatencyTrace` con métrica primaria `speech_end_to_first_audio_ms`. Persistencia en `audio_metrics` / `voice.latency.recorded` sin prompts ni secretos. Fast path y chunking TTS existen para servir esta métrica.

**Consecuencia:** Criterio F10-03; `jarvis-diag voice-trace`.

## ADR-0109 — Interactive runtime warns about fake backends

**Decisión:** Sesiones integradas (`run-integrated.ps1` / `jarvis-interactive`) deben emitir `INTERACTIVE_RUNTIME_HAS_FAKE_BACKENDS` si algún plano está en `fake`/`simulated`. No presentar fakes como capacidades reales.

**Consecuencia:** Honestidad operativa en demos; ver `INTERACTIVE_RUNTIME.md`.

## ADR-0110 — Capability status taxonomy

**Decisión:** Unificar reporte `CapabilityStatus` (`SUPPORTED`, `NOT_IMPLEMENTED`, `REGISTERED_NOT_IMPLEMENTED`, `DEFERRED`, `POLICY_DENIED`, `APP_NOT_REGISTERED`, `ACTION_REQUIRES_CONFIRMATION`, `BACKEND_UNAVAILABLE`, `MODEL_CAPABILITY_UNKNOWN`, …). Tools F0 `file.search` / `file.open` / `task.run_registered` se marcan `DEFERRED` / not implemented en broker.

**Consecuencia:** F10-08 — distinguir “no existe handler” de “política negó”.

## ADR-0111 — Learned behavior is declarative, never executable code

**Decisión:** `LearnedSkill` solo puede contener datos (YAML/JSON) con Tool IDs canónicos. Prohibido generar/ejecutar Python, JS, shell o scripts arbitrarios.

## ADR-0112 — Skills reference canonical Tool IDs

**Decisión:** Cada step referencia IDs del Tool Catalog / ToolRegistry. No aliases internos inventados (`spotify.open`).

## ADR-0113 — Policy evaluated at every skill execution

**Decisión:** Guardar un skill no congela permisos. Cada step re-evalúa PolicyEngine vía ToolBroker.

## ADR-0114 — Explicit local-user authority required for persistent learning

**Decisión:** Persistencia requiere `LearningAuthority.LOCAL_USER_EXPLICIT`. WebContext, MemoryContext y VisualContext no pueden crear proposals por sí solos.

## ADR-0115 — Corrections create proposals before persistence

**Decisión:** Frases de corrección producen `BehaviorCorrectionProposal` confirmable; nunca mutan aliases/skills en silencio.

## ADR-0116 — Learned skills separate from Obsidian memory

**Decisión:** Obsidian = memoria humana. `LearnedSkillRepository` = comportamiento ejecutable. Opcional Markdown de inspección, nunca fuente ejecutable única.

## ADR-0117 — App enrollment uses discovered verified candidates

**Decisión:** Apps nuevas pasan por `InstalledApplicationDiscovery` + confirmación. El modelo no inventa executable paths.

## ADR-0118 — App enrollment starts with minimal manifest

**Decisión:** Apps aprendidas: open/focus según policy; `supports_uia=false`; sin manifests UIA mutantes inferidos.

## ADR-0119 — Built-in safety intents cannot be shadowed

**Decisión:** `ReservedPhraseRegistry` + orden de routing (safety primero) impiden que triggers aprendidos reemplacen detente/duerme/confirm.

## ADR-0120 — Adaptive suggestions disabled by default

**Decisión:** `adaptive_suggestions_enabled=false` inicialmente. Propose, never silently learn.

## ADR-0121 — No autonomous source-code self modification

**Decisión:** Adaptive learning ≠ self-modification. F11 no edita el código de Jarvis automáticamente.

## ADR-0122 — Developer Mode is the only path for code self-improvement

**Decisión:** `ImprovementSuggestion` puede enlazar a ChangePlan (F7) solo tras confirmación explícita del usuario.

## ADR-0123 — Learned behavior survives model changes

**Decisión:** Skills/aliases viven en jarvis-core (YAML+SQLite), independientes de `conversation_model` / Cursor.

## ADR-0124 — Vision never executes coordinates

**Decisión:** Observaciones/grounding visuales no producen clicks ni `SendInput`. Solo aportan candidatos correlacionados a `UIElementRef`.

## ADR-0125 — UIA is the desktop mutation authority

**Decisión:** Mutaciones de escritorio pasan exclusivamente por patrones UIA (`Invoke`/`Value`/`Selection`/`Toggle`) vía broker.

## ADR-0126 — Grounded visual elements must resolve to UIElementRef

**Decisión:** Se reutiliza `GroundedVisualElement`; sin acción si no hay match UIA.

## ADR-0127 — UI element refs are revalidated immediately before action

**Decisión:** `UIElementResolver.revalidate` compara `runtime_identity`; stale → `UI_ELEMENT_STALE` / `UIA_TARGET_CHANGED`.

## ADR-0128 — No arbitrary keyboard fallback

**Decisión:** Prohibidos `type_keys`/`SendInput`/`pyautogui`/clipboard paste genérico como mecanismo de entrada.

## ADR-0129 — UI selectors are declarative and validated

**Decisión:** Skills/enrollment almacenan `{application_id, selector}`; validator exige `ui_step_requires_selector`.

## ADR-0130 — Learned UI skills store selectors, not runtime refs

**Decisión:** Teach Mode canonicaliza quitando `window_id`; `SkillExecutor` resuelve ventana al ejecutar.

## ADR-0131 — Manifest expansion requires explicit enrollment

**Decisión:** Ningún modelo amplía manifests; solo `ApplicationAutomationEnrollmentProposal` confirmado por usuario local.

## ADR-0132 — Sensitive fields denied for set_value

**Decisión:** `IsPassword` + heurística de nombre → `SENSITIVE_INPUT_DENIED` (mensaje hablado unificado).

## ADR-0133 — Unexpected dialogs stop execution

**Decisión:** `DialogGuard` pre/post mutación; planes se detienen sin aceptar automáticamente.

## ADR-0134 — Browser and Developer planes remain separate

**Decisión:** F12 no añade mutación Chromium vía Windows Plane ni automatización UIA de Cursor.

## ADR-0148 — Tres cerebros de conversación (Deterministic / Realtime / Deep)

**Contexto:** Un solo path Cursor para todo el diálogo añade latencia y mezcla autoridad.

**Decisión:** Enrutar por `TaskRoute` a DETERMINISTIC (local), REALTIME_CONVERSATION (backend de voz/texto corto) o DEEP_REASONING (`DelegatedTask`). Core conserva Policy/Broker.

**Consecuencias:** Contratos en `jarvis-ai-contracts`; Stage 1 usa fakes + `CurrentTextSpeechBackend`.

## ADR-0149 — ToolIntentProposal es provider-neutral

**Decisión:** Backends realtime/deep proponen `ToolIntentProposal`; solo Core → PolicyEngine → ToolBroker ejecuta. Distinto de `ToolProposal` Cursor.

## ADR-0150 — PersonaProfile proyectado; backends no poseen identidad

**Decisión:** SOUL/IDENTITY/USER/RESPONSE_STYLE viven en Core (`PersonaProfile`). Los backends reciben bloques acotados. Episodic journal es volátil; consolidator solo emite proposals.

## ADR-0151 — Stage 1 multi-model: interfaces + fakes, sin Gemini

**Contexto:** Habilitar el cableado multi-modelo sin introducir `google-genai` ni mic obligatorio.

**Decisión:**
- Default `ConversationBackendKind.CURRENT`
- Tests con `FAKE_REALTIME` + `FakeDeepReasoningBackend`
- `ConversationSession.run_text_turn` + `MultiModelDispatcher` en el runtime único
- `JARVIS_CONVERSATION_BACKEND=gemini_live` cae a `current` hasta Stage 2
- Vision package: imports WinRT/ctypes lazy para hosts no-Windows en modo fake

**Estado:** Aceptado 2026-08-11. Ver `MULTI_MODEL_CONVERSATION_ARCHITECTURE.md` y `STAGE_1_MULTI_MODEL_CLOSE_REPORT.md`.

## ADR-0152 — Stage 1.5: un cerebro de texto; PTT intacto

**Contexto:** Stage 1 cableó `MultiModelDispatcher` solo en tests (`run_text_turn`). Voz, API `conversation/turn` y `jarvis-interactive --text` seguían el path Phase 10.

**Decisión:**
- Texto producto (`jarvis-interactive --text`, `POST /v1/conversation/text`) → `run_text_turn` → dispatcher
- `POST /v1/conversation/turn` y `run_turn` siguen PTT / `push_to_talk` (no dispatcher)
- ToolIntent usa `registry.risk_map[tool_id]`, no L1 fijo
- DETERMINISTIC + `intent_handler is None` → REALTIME (no “Listo.”)
- `complete_task` retira de `active_tasks`; journal episódico solo metadatos
- No meter PTT en el dispatcher hasta Stage 2 explícito

**Estado:** Aceptado 2026-08-14.

## ADR-0153 — Stage 2A: Gemini Live texto; Gemini nunca ejecuta tools

**Contexto:** Stage 1.5 unificó el path de texto en `MultiModelDispatcher`. Faltaba un backend realtime real. PRODUCT_SPEC prohibía Gemini; la excepción debe ser estrecha.

**Decisión:**
- `JARVIS_CONVERSATION_BACKEND=gemini_live` instancia `GeminiRealtimeConversationBackend` (Live API, `response_modalities=TEXT`)
- Default sigue `CURRENT`; PTT / `run_turn` / PCM no cambian
- Gemini solo propone `ToolIntentProposal`; Core + PolicyEngine + ToolBroker ejecutan
- Allowlist L0/L1 (`audio.volume.get/set`, `window.list`, `window.active`); sin risk levels en el backend
- `GEMINI_API_KEY` solo env; `google-genai` opcional; sin key/SDK en DEVELOPMENT/TEST → error ruidoso, no fallback silencioso a Current
- Un reintento de connect; `send_audio_chunk` es no-op (audio = Stage 2B)

**Estado:** Aceptado 2026-08-14.

## ADR-0154 — Stage 2B: transporte PCM Gemini Live; harness ≠ producto

**Contexto:** Stage 2A hablaba texto con Gemini. El Protocol ya tenía `send_audio_chunk` / `ASSISTANT_AUDIO_CHUNK` como no-op. Meter PCM en `run_turn` mezclaría Phase 10 con Live.

**Decisión:**
- `GeminiRealtimeConversationBackend.enable_audio` (default False) activa `response_modalities=["AUDIO"]`
- `send_audio_chunk` reenvía PCM al Live API; ingest emite `ASSISTANT_AUDIO_CHUNK`
- `RealtimeAudioBridge` + `PcmSink` conocen PCM, no mic/PTT/broker
- Harness `/v1/diagnostics/live-audio/*` y `jarvis-diag live-audio-fixture` — no son `POST /v1/conversation/turn`
- Cero persistencia de PCM; opt-in `gemini_live` para egress a Google
- Phase 10 / `run_turn` intactos hasta Stage 2C explícito

**Estado:** Aceptado 2026-08-14.

## ADR-0155 — Stage 2C: Gemini Live Voice Conversation Runtime

**Contexto:** Stage 2B dejó transporte PCM y un harness de diagnóstico. La voz de producto seguía siendo Phase 10 (PTT → Whisper → SAPI). Hacía falta una sesión realtime persistente sin ceder autoridad a Gemini ni destruir CURRENT.

**Decisión:**

- Producto Live es `RealtimeVoiceSession` (Core). `GeminiRealtimeConversationBackend` sigue siendo adapter; nunca recibe ToolBroker.
- Devices: `RealtimePcmSource` / `RealtimePcmPlaybackSink` en audio-engine (`sounddevice`). Una frontera de resample: `jarvis_audio.pcm.resample_pcm_s16le` (entrada → 16 kHz en `send_audio_chunk`; playback abre 24 kHz).
- Activación explícita, no always-listening: `POST /v1/conversation/live/start|stop|status` y `jarvis-interactive --live`. Requiere `JARVIS_CONVERSATION_BACKEND=gemini_live` (409 si no). `/v1/conversation/turn` permanece Phase 10.
- Sesión Gemini única por activación; follow-ups no reconectan. Texto 2A sigue start/close por turno; si Live está activa → `LIVE_SESSION_ACTIVE`.
- Harness `/v1/diagnostics/live-audio/*` no es la API de producto.
- **VAD owner:** Gemini Live automatic VAD (turn-taking). Core no envía `activity_start/end`. **Fallback:** idle timeout + `live/stop` / sleep. **Barge-in:** energy gate local (umbral Phase 10) solo para `sink.clear/stop` + `backend.interrupt()`; RTT del server VAD no cumple stop inmediato. `server_content.interrupted` → evento `INTERRUPTED`. PCM de asistente en vuelo se descarta (`dropping_stale`).
- Tools: `TOOL_INTENT_PROPOSED` → `MultiModelDispatcher.execute_tool_intent` → Policy/Broker → `send_tool_result`. Allowlist Live sigue L0/L1. L2: no execute; challenge SAPI local; `VoiceConfirmationMatcher` / `POST .../live/confirm`; Gemini no confirma. L3/L4 deny.
- Routing: texto puede ser DETERMINISTIC antes del provider; voz nativa puede proponer functionCall; Core autoriza.
- Privacy: no persistir PCM ni transcript completo por defecto. Status solo metadatos (bytes, TTFB, interrupts, tools, error_code).
- CURRENT + Phase 10 + Whisper + SAPI + harness 2B intactos.

**Limitaciones (Stage 2D):** reconnect/GoAway/session resumption, AEC/tuning acústico, hot-swap de devices, métricas/coste persistidos, unificar `/turn` con Live, fast-path DETERMINISTIC sobre audio nativo.

**Manual E2E:** runbook abajo; no se declara COMPLETE de producto hasta validación con hardware + `GEMINI_API_KEY`.

### Runbook E2E (opt-in)

```text
JARVIS_CONVERSATION_BACKEND=gemini_live
GEMINI_API_KEY=...
# Headset recomendado (eco speakers→mic sin AEC).
POST /v1/conversation/live/start
# "Hola Jarvis, ¿me escuchas?" → audio en bocinas
# Follow-up sin reconectar: "¿Y cómo me llamo?"
# "pon el volumen al 30" → functionCall → Core → Policy → Broker
# Interrumpir mientras habla: "No, espera..." → stop playback + interrupt
POST /v1/conversation/live/stop  (o "puedes dormir" / sleep API)
```

Markers: `hardware` (devices), `gemini_real` (API Google). Suite default los deselecciona.

**Estado:** Aceptado 2026-08-14 (implementado en código; E2E hardware pendiente).

