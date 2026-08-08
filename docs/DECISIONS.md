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
