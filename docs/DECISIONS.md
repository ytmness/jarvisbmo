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
