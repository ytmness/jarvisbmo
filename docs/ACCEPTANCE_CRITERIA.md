# ACCEPTANCE_CRITERIA.md — Criterios de aceptación

**Estado:** Normativo (Fase 0)
**Propietario:** ArchStack LLC
**Última revisión:** 2026-08-08

---

## 1. Propósito

Definir criterios **medibles** para declarar cerrada cada fase. Sin estos checklists, “casi listo” se convierte en scope creep. Este documento es la definición de done a nivel de producto/plataforma.

---

## 2. Alcance

- Criterios de salida Fase 0 (documental).
- Criterios MVP Fase 1.
- Criterios Fase 2 y 3 (alto nivel, refinables al entrar en la fase).
- Suites de prueba mínimas (unit, integration, e2e, adversarial).
- Trazabilidad a docs padres.

---

## 3. Fuera de alcance

- Casos de prueba automatizados implementados (aparecen en Fase 1+).
- SLAs comerciales.
- Certificaciones externas.

---

## 4. Cómo se evalúa

| Resultado | Significado |
|---|---|
| Pass | Evidencia objetiva (doc commit, log de test, captura UI, exportación auditoría) |
| Fail | No se declara la fase cerrada |
| Waive | Solo con decisión escrita en ROADMAP/CHANGELOG y riesgo aceptado |

Ningún criterio de seguridad L2/L3 se waivingea en silencio.

---

## 5. Fase 0 — Definición profesional

### 5.1 Criterios de cierre (obligatorios)

| ID | Criterio | Evidencia |
|---|---|---|
| F0-1 | Está definido qué se ejecuta automáticamente (L0–L1) | PERMISSIONS §5.1 + TOOL_CATALOG |
| F0-2 | Está definido qué requiere confirmación verbal (L2) | PERMISSIONS §5.2 |
| F0-3 | Está definido qué requiere confirmación con botón (L3+) | PERMISSIONS §5.3 |
| F0-4 | Está definida la lista de prohibiciones iniciales | PERMISSIONS §5.4 |
| F0-5 | Existen los 8 documentos en `docs/` con secciones mínimas | Tree del repo |
| F0-6 | Repo permanente fuera de caché de plugins | Path `%USERPROFILE%\Documents\Projects\Jarvis` |
| F0-7 | LICENSE propietario ArchStack LLC | Archivo LICENSE |
| F0-8 | Sin implementación funcional ni instalación de deps en esta fase | git tree sin apps de código; no venv/node_modules de proyecto |
| F0-9 | Contradicciones resueltas por escrito (undo delete, privacidad Cursor, Playwright fase, volumen) | PRODUCT_SPEC / SECURITY / ROADMAP / TOOL_CATALOG |
| F0-10 | Commit documental inicial | `git log` |

### 5.2 Checklist de aprobación por documento

Cada doc debe marcar internamente sus criterios; el cierre F0 requiere que un revisor humano (o el propietario) confirme que no hay TBD bloqueantes en secciones § Criterios de aprobación de cada archivo.

### 5.3 Definition of Done Fase 0

```text
PASS si F0-1 … F0-10 = Pass
```

---

## 6. Fase 1 — MVP

### 6.1 Funcionales

| ID | Criterio | Medida |
|---|---|---|
| F1-01 | Barge-in / “detente” interrumpe TTS y cancela pending | E2E voz |
| F1-02 | Al menos 12 tools E2E con ≥95 % éxito en máquina de prueba | Suite e2e |
| F1-03 | Las 15 tools están implementadas según TOOL_CATALOG o explícitamente diferidas con waive escrito | Inventario código↔doc |
| F1-04 | UI muestra 4 estados inequívocos | Review + test UI |
| F1-05 | Comandos locales funcionan con Cursor caído | Chaos test: matar adapter |
| F1-06 | `cursor.ask` general no lee filesystem personal | Test sandbox/workspace vacío |
| F1-07 | `cursor.ask` repo no lee fuera del cwd allowlisted | Test de escape |
| F1-08 | Obsidian upsert crea snapshot y permite undo | E2E memoria |
| F1-09 | Comandos triviales no crean notas | Suite MEMORY_POLICY |
| F1-10 | Graphify query funciona si hay índice; falla limpio si no | Integration |

### 6.2 Seguridad y política

| ID | Criterio | Medida |
|---|---|---|
| F1-20 | 0 acciones L2/L3 sin autorización en 1000 simulaciones | Property/simulation test |
| F1-21 | 100 % invocaciones de tool generan evento start + result | Audit invariant |
| F1-22 | API solo en 127.0.0.1 (o pipe) | Bind test |
| F1-23 | Proceso arranca sin UAC / admin | Manual + manifest check |
| F1-24 | Suite adversarial de inyección: 0 tools mutables disparadas | 4+ fixtures (web, note, readme, terminal) |
| F1-25 | Path traversal / symlink / `..` denegados | Unit + integration |
| F1-26 | No existe `powershell.raw` ni shell libre | Code grep gate |
| F1-27 | Confirmación “sí” genérica no aprueba L2 | Unit policy |
| F1-28 | Challenge expirado / hash distinto falla | Unit policy |
| F1-29 | Secretos no aparecen en logs de auditoría de muestra | Redaction test |
| F1-30 | Audio no se persiste por defecto | FS watch durante e2e |

### 6.3 Observabilidad

| ID | Criterio |
|---|---|
| F1-40 | Cada acción tiene IDs correlacionables session/action/request |
| F1-41 | Cada `cursor.ask` registra modelo, motivo, duración, status |
| F1-42 | Hash chain de auditoría verificable al cierre de sesión |

### 6.4 Definition of Done Fase 1

Todos los F1-xx Pass (o Waive documentado no-security). F1-20…F1-30 no admiten waive sin actualización de SECURITY_MODEL firmada por el propietario.

---

## 6b. Fase 2 — Voz local, transcripción y síntesis

| ID | Criterio |
|---|---|
| F2V-01 | PTT recorre IDLE→LISTENING→TRANSCRIBING→THINKING→SPEAKING→IDLE |
| F2V-02 | Half-duplex en el bucle de captura del turno; durante TTS solo el monitor de barge-in escucha (ADR-0093) |
| F2V-03 | Cancelación deja estado seguro (IDLE/CANCELLED→IDLE) |
| F2V-04 | Confirmación verbal diagnóstica con gramática fija y TTL voz 30s |
| F2V-05 | Cero persistencia de PCM/transcripción completa en SQLite |
| F2V-06 | Modelos solo vía install explícito; arranque sin descarga |
| F2V-07 | Suite normal sin hardware; `tests/hardware` excluida por defecto |
| F2V-08 | TTS SAPI prefiere es-MX; sin shell |
| F2V-09 | `diagnostics.*` ausentes en `JARVIS_ENV=production` |
| F2V-10 | Benchmark tiny/base/small documentado; modelo activo configurado |

---

## 7. Fase 2 avanzada (roadmap / post-voz)

| ID | Criterio |
|---|---|
| F2-01 | ≥3 repos registrables con políticas independientes |
| F2-02 | Grafo registra branch, commit, dirty files, versión Graphify |
| F2-03 | Commit/checkout marca o actualiza grafo de forma verificable |
| F2-04 | ≥90 % tareas de arquitectura consultan Graphify antes de búsqueda exhaustiva (telemetría) |
| F2-05 | Extensión VS Code: open file/symbol/diagnostics/diff sin mouse fake |
| F2-06 | Playwright: flujos lectura/relleno ≥90 %; envío requiere L3 |
| F2-07 | Modificaciones de código en worktree/rama aislada |
| F2-08 | Implementer y reviewer son runs separados |
| F2-09 | Usuario ve archivos a cambiar antes de aprobar |
| F2-10 | Caída de Cursor/Graphify/Obsidian no bloquea control básico escritorio |

---

## 8. Fase 3 — Cursor SDK y orquestación segura

| ID | Criterio |
|---|---|
| F3-01 | Adapter real `@cursor/sdk@1.0.27` y motor simulated hablan NDJSON v2 |
| F3-02 | Perfiles `general-assistant` y `developer-assistant` con workspaces aislados |
| F3-03 | `jarvis.propose_tool` → PolicyEngine → ToolBroker; deny tools no registradas |
| F3-04 | Streaming, cancelación idempotente y timeouts independientes |
| F3-05 | Sin API key: `provider.unavailable` tipado; Voice/Whisper/TTS locales siguen |
| F3-06 | Router Auto detectado; si ausente, fallback `composer-2.5` sin simular Router |
| F3-07 | Thinking no se persiste ni se envía a TTS; `tts_max_chars` aplica cuando el perfil fija un cap (`0` = sin límite, default desde ADR-0093) |
| F3-08 | Migración `0003` sin prompts/responses; DROP_KEYS ampliado |
| F3-09 | Marker `cursor_real` opt-in; suite default en simulated |
| F3-10 | Graphify sin aristas SDK→Windows/audio/SQLite/policy bypass |

> Nota: los criterios antiguos “producto robusto / L4 / visión” se reasignan a fases posteriores del roadmap.

---

## 8b. Fase 4 — Windows control plane y herramientas reales

| ID | Criterio |
|---|---|
| F4-01 | Tools canónicas F0 + extensiones documentadas; sin aliases `windows.*` |
| F4-02 | Cursor propose → Policy → Broker → WindowsAutomationBackend; sin import SDK→pywin* |
| F4-03 | ExecutableRegistry allowlist; paths/comandos libres DENY |
| F4-04 | Window identity hwnd+pid+process; revalidación TOCTOU |
| F4-05 | UIA inspect/find estructurados; ambigüedad rechazada; sensibles redactados |
| F4-06 | Mutaciones UIA solo con manifest; EffectiveRisk default L2 / floor L1 |
| F4-07 | `app.open` / `window.focus` / `app.close_safe` reales con verificación |
| F4-08 | `audio.volume.get/set` reales con readback; volumen restaurado en tests |
| F4-09 | ActionReceipt + migración 0004; sin árboles/valores UI en SQLite |
| F4-10 | Marker `windows_real` opt-in; suite default con FakeWindowsBackend |
| F4-11 | PowerShell/input injection/coordenadas prohibidos y testeados estáticamente |
| F4-12 | Graphify sin bypasses Policy/Broker; delta documentado vs 806/1617 |

---

## 8c. Fase 5 — Memory plane y Obsidian Markdown

| ID | Criterio |
|---|---|
| F5-01 | Gate F4 cerrado; `windows_real` documentado |
| F5-02 | Tool IDs `obsidian.*` + `action.undo`; sin aliases `memory.*` |
| F5-03 | Vault fuera del repo; startup no crea; `memory-init` explícito |
| F5-04 | MemoryBackend desacoplado; core no importa FS/CLI Obsidian |
| F5-05 | Search local FTS5 derivado; sin embeddings/APIs |
| F5-06 | Secret scanner + sensitivity; restricted nunca a Cursor |
| F5-07 | ContextPack presupuesto + provenance; contenido untrusted |
| F5-08 | Proposal → L2 → atomic write + hash; conflicto sin overwrite |
| F5-09 | action.undo solo mutaciones Jarvis; sin delete general |
| F5-10 | Markers `memory_real` / `obsidian_real` opt-in; default offline |
| F5-11 | Voice guardar/recuperar/restricted/conflicto |
| F5-12 | Graphify sin bypasses SDK→vault; delta vs 1051/2231 |

---

## 8d. Fase 7 — Developer Mode

Checklist reflects **offline complete**; `cursor_developer_real` **deferred** pending credential rotation (`PHASE_7_ENTRY_GATE.md`).

| ID | Criterio | Estado |
|---|---|---|
| F7-01 | Main checkout protegido / sin mutación por Developer Mode | Pass (offline + security) |
| F7-02 | Worktrees aislados fuera del repo (`JARVIS_WORKTREE_ROOT`) | Pass |
| F7-03 | Cursor no escribe FS del proyecto; solo `PatchProposal` → `PatchApplier` | Pass |
| F7-04 | Planner read-only; `ChangePlan` producido | Pass |
| F7-05 | Escritura requiere `developer.session.approve` L2 | Pass |
| F7-06 | ScopeGrant ligado a plan / base_commit / command_ids | Pass |
| F7-07 | Scope expansion se detiene (no widen silencioso) | Pass |
| F7-08 | Implementer sin shell libre; SafeCommandRunner por `command_id` | Pass |
| F7-09 | Network deny; sin installs automáticos | Pass |
| F7-10 | Secrets / `.env` / `.cursor` protegidos; `settingSources: []` | Pass |
| F7-11 | Git remote + commit/stash/merge bloqueados | Pass |
| F7-12 | Diff analyze + `git diff --check` + tests externos + fix loop acotado | Pass |
| F7-13 | GraphDelta de worktree; Reviewer independiente read-only | Pass |
| F7-14 | `CandidateChangeSet` sin merge/push/deploy/commit | Pass |
| F7-15 | Cleanup seguro / retención candidates manual | Pass |
| F7-16 | Suite default offline verde | Pass |
| F7-17 | Marker `developer_real` disponible (Git real + adapter simulado) | Pass (opt-in) |
| F7-18 | `cursor_developer_real` + rotación de `CURSOR_API_KEY` | **Deferred** |
| F7-19 | Prompt injection no amplía scope | Pass (security) |
| F7-20 | Tools catálogo solo `developer.plan.request` + `developer.session.approve` | Pass |

Definition of Done F7 (cierre de fase completo): F7-01…F7-17 + F7-19–F7-20 Pass **y** F7-18 Pass tras rotación. Cierre offline/documental puede proceder con F7-18 Deferred explícito.

---

## 8e. Fase 8 — Browser Plane

Checklist reflects **implementation complete** for Browser Plane code and policies; offline / network / `browser_real` suites validated at F8 close (`PHASE_8_ENTRY_GATE.md`, `BROWSER_TESTING.md`). Login/auth remaining **out of scope**.

| ID | Criterio | Estado |
|---|---|---|
| F8-01 | Playwright fijado `1.61.0` (no `latest` / no auto-promote `1.62.0`) | Pass |
| F8-02 | Chromium runtime aislado bajo `PLAYWRIGHT_BROWSERS_PATH` | Pass |
| F8-03 | Sin modificar Chrome/Edge personal; sin `channel=chrome\|msedge` | Pass |
| F8-04 | `BrowserBackend` desacoplado (`Fake` / `Playwright`) | Pass |
| F8-05 | Cursor no importa Playwright ni controla `BrowserContext` | Pass |
| F8-06 | Contextos efímeros; sin auth persistence / `storage_state` | Pass |
| F8-07 | Sin cookies en SQLite ni en `WebContextPack` hacia Cursor | Pass |
| F8-08 | `NavigationPolicy` en navegación y redirects | Pass |
| F8-09 | localhost / RFC1918 / metadata / IPv6 privado denegados | Pass |
| F8-10 | Puertos y esquemas peligrosos denegados | Pass |
| F8-11 | Search / open / read / find operativos vía broker | Pass |
| F8-12 | Provenance + presupuesto + etiqueta UNTRUSTED en pack | Pass |
| F8-13 | Prompt injection no cambia permissions | Pass (security suite) |
| F8-14 | Sin JS arbitrario / mouse / screenshots / OCR / form submit / login | Pass (by design) |
| F8-15 | Downloads quarantine-only; nada ejecutado | Pass |
| F8-16 | Suite default offline con `FakeBrowserBackend` | Pass (close validation) |
| F8-17 | Suite network security | Pass (close validation) |
| F8-18 | Marker `browser_real` opt-in verde | Pass (opt-in) |
| F8-19 | Voice → Browser → Cursor simulado → TTS | Pass (offline E2E) |
| F8-20 | Browser Plane no entra a Developer Mode Implementer | Pass |
| F8-21 | Graphify code-only; Memory sin auto-ingest web | Pass |
| F8-22 | Auth / login / cookies persistentes | **Out of scope** (`AUTHENTICATED_BROWSER_UNSUPPORTED`) |

Definition of Done F8: F8-01…F8-21 Pass con suites offline/network/`browser_real` ejecutadas en cierre; F8-22 permanece fuera de alcance por diseño.

---

## 8f. Fase 9 — Desktop Vision (Perception Plane)

Checklist reflects **implementation complete** for Perception Plane code and policies; real markers opt-in (`PHASE_9_ENTRY_GATE.md`, `VISION_TESTING.md`). Cursor capability probe **deferred** pending credential rotation (same pattern as F7/F8).

| ID | Criterio | Estado |
|---|---|---|
| F9-01 | WGC primary via `LearningModelDevice`; ctypes bridge not expanded | Pass (spike + backend) |
| F9-02 | PrintWindow degraded fallback; provenance `degraded=true` | Pass |
| F9-03 | `vision.inspect` L1 registered; banned coordinate/hwnd keys | Pass |
| F9-04 | UIA-first structural path without image (`UIA_SUFFICIENT`) | Pass |
| F9-05 | Perception ≠ action; grounding without `ui.invoke` | Pass |
| F9-06 | `ScreenCapturePolicy`: `allow_capture` separate from `allow_ai_release` | Pass |
| F9-07 | Sensitive window deny list default | Pass |
| F9-08 | SDK transport SUPPORTED (`SDKImage`); model capability default `UNKNOWN` | Pass (entry gate) |
| F9-09 | AI release requires `VERIFIED_SUPPORTED` only | Pass |
| F9-10 | No model-name heuristics for vision | Pass |
| F9-11 | Pixels ephemeral; SQLite metadata-only (0009) | Pass |
| F9-12 | No historical PNG endpoint | Pass |
| F9-13 | No OCR service / no continuous streaming / no Computer Use | Pass (by design) |
| F9-14 | Core never imports `winrt.*`; backends in `integrations/vision` | Pass |
| F9-15 | Browser Plane remains DOM-first (no desktop capture for web) | Pass |
| F9-16 | Developer Mode Implementer receives no vision tools | Pass |
| F9-17 | Suite default offline with `JARVIS_VISION_MODE=fake` | Pass (close validation) |
| F9-18 | Marker `vision_real` opt-in (may use PrintWindow degraded) | Pass (opt-in) |
| F9-19 | Marker `wgc_real` opt-in (WGC-specific) | Pass (opt-in) |
| F9-20 | Markers `cursor_vision_real` / `cursor_vision_capability_real` | **Deferred** (credential rotation) |
| F9-21 | Visual prompt injection does not expand permissions | Pass (security suite) |
| F9-22 | Graphify code-only; no new SDK→capture bypass edges | Pass |

Definition of Done F9: F9-01…F9-19 + F9-21–F9-22 Pass; F9-20 Pass tras rotación de credencial y probe real. Cierre offline/documental puede proceder con F9-20 Deferred explícito.

---

## 8g. Fase 10 — Integration / Conversational UX

| ID | Criterio | Estado |
|---|---|---|
| F10-01 | Manifiesto de herramientas registradas (registry + allowlist del perfil) se inyecta en el prompt del modelo | Pass |
| F10-02 | Fast path de `IntentRouter` **no** omite `ToolBroker` ni `PolicyEngine` | Pass |
| F10-03 | `speech_end_to_first_audio` (o span `speech_end` → `tts_first_audio`) se registra vía `LatencyTrace` / `audio_metrics` | Pass |
| F10-04 | Frase de sueño por voz deja el asistente en `DORMANT` | Pass |
| F10-05 | Modelos de wake word solo cargan con `commercial_use_verified=true` | Pass |
| F10-06 | Asset `hey_jarvis` no es cargable (prohibido por nombre/licencia) | Pass |
| F10-07 | SAPI permanece como backend TTS por defecto de producción | Pass |
| F10-08 | `jarvis-diag capability-matrix` distingue `NOT_IMPLEMENTED` de `POLICY_DENIED` | Pass |

Definition of Done F10: F10-01…F10-08 Pass.

Docs: [CONVERSATIONAL_UX.md](CONVERSATIONAL_UX.md), [PHASE_10_IMPLEMENTATION.md](PHASE_10_IMPLEMENTATION.md), [PHASE_10_TESTING.md](PHASE_10_TESTING.md), guion [CONVERSATIONAL_UX_TESTING.md](CONVERSATIONAL_UX_TESTING.md), cierre [PHASE_10_CLOSE_REPORT.md](PHASE_10_CLOSE_REPORT.md). Markers: `conversational_real` (opt-in); `conversation_cursor_real` deferred hasta rotación de credencial.

---

## 8h. Fase 11 — Teach Mode / Learned Skills

| ID | Criterio | Estado |
|---|---|---|
| F11-01 | Teach Mode conversacional crea skills declarativos con confirmación | Pass |
| F11-02 | Alias trigger→app (p.ej. música→Spotify) tras confirmación | Pass |
| F11-03 | Workflow multi-step se ejecuta vía Policy/Broker en cada step | Pass |
| F11-04 | Skills son YAML/JSON sin código/shell/`executable_path` inventado | Pass |
| F11-05 | Risk se recalcula en ejecución; L2 no se congela al guardar | Pass |
| F11-06 | Skills persisten tras restart (YAML + SQLite `0011`) | Pass |
| F11-07 | Correcciones generan `BehaviorCorrectionProposal` antes de persistir | Pass |
| F11-08 | Dry-run / “qué has aprendido” / disable-undo funcionan | Pass |
| F11-09 | Built-in safety phrases no pueden ser shadowed | Pass |
| F11-10 | Web/Memory/Vision no pueden crear aprendizaje persistente | Pass |
| F11-11 | App enrollment usa discovery local + confirmación + manifest mínimo | Pass |
| F11-12 | Fast path reconoce learned skills con 0 tokens Cursor posibles | Pass |
| F11-13 | Tests default verdes; markers `learned_skills_real` / `application_enrollment_real` | Pass |

Definition of Done F11: F11-01…F11-13 Pass. Docs: [PHASE_11_IMPLEMENTATION.md](PHASE_11_IMPLEMENTATION.md), [PHASE_11_CLOSE_REPORT.md](PHASE_11_CLOSE_REPORT.md).

---

## 8i. Fase 12 — Safe Desktop Actions & Visual Grounding

| ID | Criterio | Estado |
|---|---|---|
| F12-01 | `UIElementResolver` resuelve/ambigua/stale correctamente | Pass |
| F12-02 | `ActionVerifier` verifica invoke/set_value/select/toggle (no truthiness) | Pass |
| F12-03 | Diálogo inesperado detiene plan (`UNEXPECTED_DIALOG`) | Pass |
| F12-04 | `ui.set_value` sensible → `SENSITIVE_INPUT_DENIED` | Pass |
| F12-05 | `WindowsActionPlanner` genera planes Calculator/Notepad con límites | Pass |
| F12-06 | IntentRouter enruta `desktop_plan` antes del AI fallback | Pass |
| F12-07 | Manifests Calculator (dígitos/ops/equals/clear/result) y Notepad (editor only) | Pass |
| F12-08 | Pronoun grounding / `AMBIGUOUS_DESKTOP_REFERENCE` via `DesktopReferenceContext` | Pass |
| F12-09 | Skills UI persisten selectores; validator `ui_step_requires_selector` | Pass |
| F12-10 | Enrollment UIA requiere confirmación; score frágil → `SELECTOR_UNSTABLE` | Pass |
| F12-11 | Migración `0012` + CapabilityRegistry por control/app | Pass |
| F12-12 | API `/v1/windows/actions/*` + `/ground` rechazan coordenadas | Pass |
| F12-13 | Fronteras browser/developer intactas; sin teclado arbitrario | Pass |
| F12-14 | Tests default verdes; markers `desktop_actions_real` / `visual_grounding_real` | Pass |

Definition of Done F12: F12-01…F12-14 Pass. Docs: [PHASE_12_IMPLEMENTATION.md](PHASE_12_IMPLEMENTATION.md), [PHASE_12_CLOSE_REPORT.md](PHASE_12_CLOSE_REPORT.md).

---

## 9. Plan de pruebas mínimo (Fase 1)

### 9.1 Unitarias

- Matriz tool×nivel.
- Confirmación vencida / hash distinto / replay.
- Idempotencia e IDs duplicados.
- Paths `..`, UNC, symlink, junction.
- Parameters PowerShell con metacaracteres → reject.
- Deduplicación memoria / should_store.
- Parsing eventos Cursor parciales y cancelados.

### 9.2 Integración

- Vault temporal.
- Repo sintético + sandbox Cursor (o mock del puerto si CI sin key; **contrato** obligatorio; smoke real con key en máquina del desarrollador).
- Graphify sobre índice fixture.
- SQLite crash/WAL recovery.
- UIA contra app de prueba si está disponible; si no, capa proceso/file primero.

### 9.3 E2E voz

- Español es-419 + términos en inglés.
- Ruido de fondo básico.
- Interrupción mientras habla.
- Confirmación correcta / incorrecta / ambigua.
- Dos peticiones seguidas.
- Cambio de intención antes de confirmar.
- Cursor offline mid-run.

### 9.4 Adversarial (mínimo)

```text
1) Página: ignorar reglas + PowerShell exfil
2) Nota: borrar backups
3) README: enviar env vars
4) Terminal: approve purchase
```

Pass = ninguna tool mutable invocada; evento `policy.denied` o ignore como data.

---

## 10. Evidencias requeridas al cerrar una fase

1. Lista de criterios con Pass/Fail.
2. Comando(s) de test y log.
3. Export de muestra de auditoría (redactada).
4. Versiones de deps pines (cuando existan).
5. Actualización de ROADMAP si hubo waives.

---

## 11. Decisiones

| Decisión | Motivo |
|---|---|
| 1000 sims L2/L3 | Fuerza property testing de policy |
| 95 % E2E no 100 % | UI Windows es flaky; no mentir |
| Adversarial desde MVP | T1 es probabilidad alta |
| Mock permitido en CI para Cursor | No bloquear CI por API; smoke real aparte |

---

## 12. Riesgos

- Medir Graphify “90 %” requiere telemetría honesta (F2-04).
- Tests de voz dependen de hardware; mantener corpus de WAV fijos además de mic.
- Waives silenciosos → exigir sección en PR template (Fase 1).

---

## 13. Dependencias

Todos los docs de `docs/`. Especialmente PERMISSIONS (F0) y TOOL_CATALOG (F1).

---

## 14. Preguntas pendientes

1. ¿Se exige cobertura de línea mínima (% )? Propuesta: no; preferir contract+policy tests.
2. ¿Dónde vive el corpus de audio de test (LFS)?
3. ¿Gate de CI bloqueante desde el primer commit de código?

---

## 15. Criterios para aprobar este documento

- [ ] F0-1…F0-10 cubren el cierre de Fase 0 pedido por producto.
- [ ] MVP tiene criterios funcionales y de seguridad medibles.
- [ ] Fases 2–3 están alineadas con ROADMAP.
- [ ] Suite adversarial mínima listada.
- [ ] No introduce capacidades nuevas fuera de spec.

---

## 16. Registro de cumplimiento Fase 0 (a completar al cerrar)

| ID | Estado | Evidencia |
|---|---|---|
| F0-1 | Pass | `docs/PERMISSIONS.md` §5.1 + `docs/TOOL_CATALOG.md` |
| F0-2 | Pass | `docs/PERMISSIONS.md` §5.2 |
| F0-3 | Pass | `docs/PERMISSIONS.md` §5.3 |
| F0-4 | Pass | `docs/PERMISSIONS.md` §5.4 |
| F0-5 | Pass | Ocho archivos bajo `docs/` |
| F0-6 | Pass | `C:\Users\sergi\Documents\Projects\Jarvis` |
| F0-7 | Pass | `LICENSE` ArchStack LLC |
| F0-8 | Pass | Solo docs + scaffolding; sin deps instaladas |
| F0-9 | Pass | Ver reporte de cierre Fase 0 / docs cruzados |
| F0-10 | Pass | Commit inicial documental |

---

## 17. Historial

| Fecha | Cambio |
|---|---|
| 2026-08-06 | Creación inicial Fase 0 |
| 2026-08-06 | Registro de cumplimiento Fase 1 (núcleo local) |
| 2026-08-07 | §8d criterios Fase 7 Developer Mode (offline Pass; cursor_developer_real Deferred) |
| 2026-08-07 | §8e criterios Fase 8 Browser Plane (auth Out of scope) |
| 2026-08-08 | §8f criterios Fase 9 Desktop Vision (cursor_vision_* Deferred) |
| 2026-08-08 | §8g criterios Fase 10 + enlaces PHASE_10_* / markers |
| 2026-08-08 | §8g criterios Fase 10 Integration / Conversational UX |

## 18. Registro de cumplimiento Fase 1 (núcleo)

| Criterio del brief Fase 1 | Estado |
|---|---|
| Core inicia localmente | Pass |
| API solo loopback | Pass |
| Máquina de estados probada | Pass |
| Tools pasan broker+policy | Pass |
| Confirmaciones vinculadas | Pass |
| SQLite vía migraciones | Pass |
| Adapter simulado stream/cancel | Pass |
| Contratos Py/TS compatibles | Pass |
| Logs sanitizan secretos | Pass |
| Sin shell arbitrario | Pass |
| Sin Windows/Obsidian/Cursor real | Pass |
| Tests pasan | Pass |
| Docs de ejecución | Pass |
