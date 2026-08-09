# TOOL_CATALOG.md â€” CatÃ¡logo de herramientas MVP

**Estado:** Normativo (Fase 0)
**Propietario:** ArchStack LLC
**Ãšltima revisiÃ³n:** 2026-08-06
**Conteo MVP:** 15 herramientas + 2 controles de sesiÃ³n

---

## 1. PropÃ³sito

Inventario cerrado y tipado de lo que el broker puede ejecutar en el MVP. Si no estÃ¡ aquÃ­, **no existe** para el modelo. AÃ±adir una herramienta requiere actualizar este documento, PERMISSIONS y ACCEPTANCE_CRITERIA antes del cÃ³digo.

---

## 2. Alcance

- 15 tools del broker.
- Controles de sesiÃ³n (no cuentan en el cupo 12â€“15).
- Schemas de entrada, recibos, errores, undo y ejemplos JSON.
- Perfiles de `cursor.ask`.

---

## 3. Fuera de alcance

- Herramientas Fase 2+ (Playwright, VS Code extension API, subagentes write, graphify.update automÃ¡tico, etc.).
- `powershell.raw`, `input.click`, `vision.*`, `git.push`, `files.delete`.

---

## 4. Convenciones

- Nombres: `dominio.accion` en `snake` / puntos.
- `additionalProperties: false` en todos los schemas de args.
- El broker **revalida** `risk` segÃºn este catÃ¡logo; el valor del modelo se ignora si diverge.
- Ids: `win_*`, `act_*`, `ses_*` con charset `[A-Za-z0-9_-]+`.
- Errores comunes: `VALIDATION_ERROR`, `POLICY_DENIED`, `CONTEXT_STALE`, `NOT_FOUND`, `TIMEOUT`, `DEPENDENCY_DOWN`, `CANCELLED`, `SECURITY_VIOLATION`.

### Controles de sesiÃ³n (fuera del cupo)

| Nombre | DescripciÃ³n |
|---|---|
| `system.get_status` | Salud de audio, broker, sqlite, cursor adapter, obsidian path |
| `audio.stop` | Corta TTS, cancela pending, cancela cursor runs |

---

## 5. Resumen de las 15 + extensiones Fase 4

Las **15 tools de producto** originales permanecen estables. Fase 4 **extiende** el catÃ¡logo con capabilities Windows/UIA/volumen de lectura; no renombra ni crea aliases `windows.*`.

| # | Tool | Risk | Auth | Notas |
|---|---|---|---|---|
| 1 | `window.list` | L0 | Auto | CanÃ³nica F0 |
| 2 | `window.focus` | L1 | Auto | CanÃ³nica F0 |
| 3 | `app.open` | L1 | Auto | CanÃ³nica F0 |
| 4 | `app.close_safe` | L2 | Verbal | CanÃ³nica F0 |
| 5 | `file.search` | L0 | Auto | Canónica F0 — **DEFERRED / REGISTERED_NOT_IMPLEMENTED** (Phase 10; no broker handler) |
| 6 | `file.open` | L1 | Auto | Canónica F0 — **DEFERRED / REGISTERED_NOT_IMPLEMENTED** (Phase 10; no broker handler) |
| 7 | `audio.volume.set` | L1 | Auto | CanÃ³nica F0 |
| 8 | `task.run_registered` | L1/L2 | SegÃºn task | Canónica F0 — **DEFERRED / REGISTERED_NOT_IMPLEMENTED** (Phase 10; no broker handler conversacional) |
| 9 | `cursor.ask` | L0 | Auto | CanÃ³nica F0 |
| 10 | `cursor.run.cancel` | L1 | Auto | CanÃ³nica F0 |
| 11 | `obsidian.search` | L0 | Auto | CanÃ³nica F0 |
| 12 | `obsidian.note.propose` | L0 | Auto | CanÃ³nica F0 |
| 13 | `obsidian.note.upsert` | L2 | Verbal | CanÃ³nica F0 |
| 14 | `graphify.query` | L0 | Auto | CanÃ³nica F0 |
| 15 | `action.undo` | L2 | Verbal | CanÃ³nica F0 |

### 5.0 Extensiones Windows / UI Automation (Fase 4)

> **ADR-0021:** ids canÃ³nicos F0 se conservan. Los nombres `windows.*` del brief de Fase 4 son conceptuales. Las mutaciones UIA tienen riesgo gobernado por manifest (`default L2`, piso `L1`, sin L0).

| Tool | Risk | Auth | Notas |
|---|---|---|---|
| `window.active` | L0 | Auto | Ventana foreground |
| `audio.volume.get` | L0 | Auto | Lectura master volume |
| `ui.inspect` | L0 | Auto | Ãrbol UIA acotado y sanitizado |
| `ui.find` | L0 | Auto | ResoluciÃ³n de selector estructurado |
| `ui.invoke` | manifest (default L2, floor L1) | SegÃºn EffectiveRisk | Solo si manifest autoriza |
| `ui.set_value` | manifest (default L2, floor L1) | SegÃºn EffectiveRisk | Nunca password/credential |
| `ui.select` | manifest (default L2, floor L1) | SegÃºn EffectiveRisk | |
| `ui.toggle` | manifest (default L2, floor L1) | SegÃºn EffectiveRisk | |

Sin `ApplicationAutomationManifest` aplicable â†’ `DENY`. Cursor nunca propone ni modifica `risk_level`.

### 5.0b Extensiones Memory / Obsidian (Fase 5)

> **ADR-0027:** el dominio interno es `Memory*`; los Tool IDs canÃ³nicos permanecen `obsidian.*` + `action.undo`. Los nombres `memory.*` del brief son conceptuales (HTTP/CLI/eventos pueden usarlos). Sin aliases tool.

| Tool | Risk | Auth | Notas |
|---|---|---|---|
| `obsidian.note.read` | L0 | Auto | Lectura local en scopes; **no** libera a Cursor |
| `obsidian.note.open` | L1 | Auto | Abre nota vÃ­a URI builder tipado (UX) |

SemÃ¡ntica reforzada:

- `obsidian.search` â†’ bÃºsqueda local; snippets pueden alimentar un `ContextPack` bajo Policy.
- `obsidian.note.propose` â†’ crea `MemoryProposal` (no escribe).
- `obsidian.note.upsert` â†’ solo ejecuta un proposal confirmado; operaciones `create_note` \| `append_managed_section`.
- `action.undo` â†’ undo transversal; despacha a `MemoryUndoHandler` cuando el `action_id` es un MemoryCommit.

### 5.0c Extensiones Developer Mode (Fase 7)

> **ADR-0047 / ADR-0048:** Cursor **autora** cambios; Jarvis **aplica** mediante `PatchApplier`. No hay Tool IDs para git libre, shell libre, worktree ni merge. Sin aliases `dev.*` / `code.*` / `git.*` / `repo.*` como tools.

| Tool | Risk | Auth | Notas |
|---|---|---|---|
| `developer.plan.request` | L0 | Auto | Solo lectura: produce `ChangePlan`; no crea worktree ni escritura |
| `developer.session.approve` | L2 | Verbal | Concede `DevelopmentScopeGrant` ligado a `session_id` + `change_plan_id` + `plan_hash` + `command_ids` |

**Custom tools de frontera (NO Tool IDs del broker):**

| Custom tool | Rol | Nota |
|---|---|---|
| `jarvis.source.request` | Planner / Implementer / Reviewer | Round-trip al core; release acotado vÃ­a `SourceSnippetService` |
| `jarvis.propose_patch` | Solo Implementer | Entrega `PatchProposal`; **no** escribe filesystem |
| `jarvis.propose_tool` | Existente (F3) | Frontera ToolProposal â†’ broker |

Operaciones internas (no model-facing): creaciÃ³n de worktree, git diff, graph delta, SafeCommandRunner, orquestaciÃ³n de reviewer, cleanup.

### 5.0d Extensiones Browser Plane (Fase 8)

> **ADR-0064…0078:** Playwright aisla Chromium; Cursor solo recibe WebContextPack. Sin aliases web.* / playwright.* / chrome.* como tools. Sin Playwright MCP.

| Tool | Risk | Auth | Notas |
|---|---|---|---|
| `browser.search` | L0 | Auto | Discovery pública; no libera DOM; evidencia vía páginas reales |
| `browser.read` | L0 | Auto | WebContextPack sanitizado; L0 ≠ release completo a Cursor |
| `browser.find` | L0 | Auto | Búsqueda de texto en página actual de la sesión |
| `browser.open` | L1 | Auto | Navegación sujeta a NavigationPolicy (SSRF/puertos/esquemas) |

**No model-facing en F8** (API/CLI local únicamente; riesgo baseline documentado):

| Capability | Baseline risk | Nota |
|---|---|---|
| `tabs.list` | L0 | Lista tabs de la sesión browser |
| `back` / `forward` | L1 | Historial de la sesión efímera |
| `tabs.open` / `tabs.close` | L1 | Sujetos a max_pages_per_session |

Sin submit, sin login, sin evaluate, sin tool de cookies, sin uploads.

### 5.0e Extensiones Vision Plane (Fase 9)

> **ADR-0079+:** Captura local bajo ScreenCapturePolicy; Cursor solo recibe VisualContextPack cuando `release_to_ai=true` y la capability del modelo es `VERIFIED_SUPPORTED`. Sin coordenadas, hwnd, region ni acciones en el schema.

| Tool | Risk | Auth | Notas |
|---|---|---|---|
| `vision.inspect` | L1 | Auto | Captura ventana autorizada + VisualContextPack; UIA-first para preguntas estructurales |

**No model-facing en F9** (API/CLI local únicamente):

| Capability | Baseline risk | Nota |
|---|---|---|
| `GET /v1/vision/status` | L0 | Estado del backend y budgets |
| `GET /v1/vision/captures/{id}/metadata` | L0 | Solo metadatos SQLite (sin PNG) |
| `POST /v1/vision/captures/{id}/analyze` | L1 | Re-análisis desde metadatos |
| `POST /v1/vision/dev/save-test-capture` | L1 | Dev-only en modo fake |

Sin endpoint PNG histórico. Imagen en memoria transitoria; dispose obligatorio.

### 5.1 Tools diagnÃ³sticas de Fase 1 (fuera del cupo de 15)

> **ADR-0002:** namespace `diagnostics.*` para desarrollo y pruebas. No cuentan en el cupo de producto. Deshabilitables por configuraciÃ³n en fases posteriores. Implementadas en Fase 1 junto con controles de sesiÃ³n.

| Tool | Risk | Notas |
|---|---|---|
| `system.get_status` | L0 | Control de sesiÃ³n / health |
| `audio.stop` | L1 | Control de sesiÃ³n |
| `diagnostics.echo` | L0 | Dev-only |
| `diagnostics.wait` | L0 | Dev-only / timeouts |
| `diagnostics.fail` | L0 | Dev-only |
| `diagnostics.require_confirmation` | L2 | Dev-only / flujo L2 |

Las 15 tools de producto **no** estÃ¡n implementadas en Fase 1 (salvo los controles de sesiÃ³n listados).

---

## 6. Definiciones

### 6.1 `window.list`

**DescripciÃ³n:** Enumera ventanas de nivel superior visibles en la sesiÃ³n actual.
**Risk:** L0
**Undo:** no

**Input schema:**

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "include_minimized": { "type": "boolean", "default": false },
    "name_contains": { "type": "string", "maxLength": 128 }
  }
}
```

**Resultado:**

```json
{
  "windows": [
    {
      "window_id": "win_01A",
      "title": "Somnus â€” Visual Studio Code",
      "process_name": "Code.exe",
      "pid": 4521
    }
  ]
}
```

---

### 6.2 `window.focus`

**DescripciÃ³n:** Enfoca una ventana por ID efÃ­mero obtenido vÃ­a `window.list`.
**Risk:** L1
**Undo:** restaurar `previous_window_id` si se capturÃ³

**Input:**

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["window_id"],
  "properties": {
    "window_id": {
      "type": "string",
      "pattern": "^win_[A-Za-z0-9_-]+$"
    },
    "expected_title": { "type": "string", "maxLength": 256 }
  }
}
```

**Errores:** `NOT_FOUND`, `CONTEXT_STALE` (si `expected_title` no coincide).

**Ejemplo request args:**

```json
{
  "window_id": "win_01A",
  "expected_title": "Somnus â€” Visual Studio Code"
}
```

---

### 6.3 `app.open`

**DescripciÃ³n:** Inicia una aplicaciÃ³n registrada.
**Risk:** L1
**Undo:** no automÃ¡tico (cerrar requiere `app.close_safe`)

**Input:**

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["executable_id"],
  "properties": {
    "executable_id": {
      "type": "string",
      "enum": ["vscode", "obsidian", "terminal", "explorer", "browser"]
    },
    "args": {
      "type": "array",
      "maxItems": 20,
      "items": { "type": "string", "maxLength": 1024 }
    },
    "working_directory_id": {
      "type": "string",
      "description": "ID de root allowlisted, no path libre"
    }
  }
}
```

El enum inicial es ilustrativo; el registro real vive en config local, pero **nunca** acepta path de ejecutable crudo del modelo.

**Ejemplo:**

```json
{
  "executable_id": "vscode",
  "args": [],
  "working_directory_id": "repo_somnus"
}
```

---

### 6.4 `app.close_safe`

**DescripciÃ³n:** Intenta cerrar una app/ventana de forma segura. No fuerza kill `-Force` en MVP.
**Risk:** L2
**Auth:** challenge verbal
**Undo:** no recupera documentos no guardados (impact debe decirlo)

**Input:**

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["target"],
  "properties": {
    "target": {
      "type": "object",
      "additionalProperties": false,
      "required": ["kind"],
      "properties": {
        "kind": { "type": "string", "enum": ["window_id", "executable_id"] },
        "window_id": { "type": "string", "pattern": "^win_[A-Za-z0-9_-]+$" },
        "executable_id": { "type": "string", "maxLength": 64 }
      }
    },
    "save_prompt_behavior": {
      "type": "string",
      "enum": ["cancel_if_unsaved", "allow_app_prompt"],
      "default": "cancel_if_unsaved"
    }
  }
}
```

**Challenge ejemplo:** `confirmo cerrar vscode`

---

### 6.5 `file.search`

**Estado:** **DEFERRED / REGISTERED_NOT_IMPLEMENTED** (Phase 10). Permanece en el catálogo canónico; `capability-matrix` reporta `DEFERRED` / `NOT_IMPLEMENTED` (no `POLICY_DENIED`). No eliminar este esquema. No hay handler en el broker conversacional.

**DescripciÃ³n:** Busca archivos bajo roots allowlisted.
**Risk:** L0

**Input:**

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["root_id", "query"],
  "properties": {
    "root_id": { "type": "string", "maxLength": 64 },
    "query": { "type": "string", "minLength": 1, "maxLength": 200 },
    "glob": { "type": "string", "maxLength": 100 },
    "limit": { "type": "integer", "minimum": 1, "maximum": 100, "default": 20 }
  }
}
```

**Security:** resolve path; deny escape del root.

---

### 6.6 `file.open`

**Estado:** **DEFERRED / REGISTERED_NOT_IMPLEMENTED** (Phase 10). Permanece en el catálogo canónico; `capability-matrix` reporta `DEFERRED` / `NOT_IMPLEMENTED` (no `POLICY_DENIED`). No eliminar este esquema. No hay handler en el broker conversacional.

**DescripciÃ³n:** Abre un archivo con el handler del sistema o app registrada, solo si la ruta canÃ³nica estÃ¡ bajo root allowlisted.
**Risk:** L1

**Input:**

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["root_id", "relative_path"],
  "properties": {
    "root_id": { "type": "string" },
    "relative_path": {
      "type": "string",
      "maxLength": 512,
      "pattern": "^(?!.*\\.\\.)(?!/).+"
    },
    "executable_id": { "type": "string" }
  }
}
```

---

### 6.7 `audio.volume.set`

**DescripciÃ³n:** Ajusta el volumen de salida por defecto.
**Risk:** L1
**Undo:** restaurar `previous_level`

**Input:**

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["level"],
  "properties": {
    "level": {
      "type": "integer",
      "minimum": 0,
      "maximum": 100
    },
    "muted": { "type": "boolean" }
  }
}
```

**PolÃ­tica extra:** saltos absolutos que suban mÃ¡s de +30 puntos en una sola acciÃ³n pueden requerir L2 en config futura; MVP: cap hard 100, soft warning en UI si > 85.

---

### 6.7a `window.active` (Fase 4)

**DescripciÃ³n:** Devuelve la ventana foreground actual como `WindowRef` sanitizado.
**Risk:** L0
**Undo:** no

**Input:** `{}` (sin propiedades).

**Resultado:** un `WindowRef` o `null` si no hay ventana usable. Incluye `window_id`, `pid`, `process_name`, `executable_id` si se resuelve, flags de visibilidad/foreground; **no** HWND crudo hacia Cursor ni tÃ­tulo completo sensible.

---

### 6.7b `audio.volume.get` (Fase 4)

**DescripciÃ³n:** Lee el volumen master y estado mute del endpoint de salida por defecto.
**Risk:** L0
**Undo:** no

**Input:** `{}`.

**Resultado:** `{ "level": 0-100, "muted": boolean }`.

---

### 6.7c `ui.inspect` (Fase 4)

**DescripciÃ³n:** Inspecciona un subÃ¡rbol UIA acotado de una ventana.
**Risk:** L0
**Undo:** no

**Input:**

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["window_id"],
  "properties": {
    "window_id": { "type": "string", "pattern": "^win_[A-Za-z0-9_-]+$" },
    "max_depth": { "type": "integer", "minimum": 1, "maximum": 8, "default": 4 },
    "max_nodes": { "type": "integer", "minimum": 1, "maximum": 500, "default": 200 }
  }
}
```

**PolÃ­tica:** controles `IsPassword` / credential â†’ `sensitive=true` sin valores. Nunca se lee `ValuePattern` de password. No se persiste el Ã¡rbol completo.

---

### 6.7d `ui.find` (Fase 4)

**DescripciÃ³n:** Resuelve un `UISelector` estructurado dentro de una ventana.
**Risk:** L0
**Undo:** no

**Input:**

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["window_id", "selector"],
  "properties": {
    "window_id": { "type": "string", "pattern": "^win_[A-Za-z0-9_-]+$" },
    "selector": { "type": "object" }
  }
}
```

**Errores:** `UIA_ELEMENT_NOT_FOUND` (0), `UIA_ELEMENT_AMBIGUOUS` (>1). Nunca first-match automÃ¡tico.

---

### 6.7e Acciones UIA mutantes (Fase 4)

Tools: `ui.invoke`, `ui.set_value`, `ui.select`, `ui.toggle`.

**Risk mode:** `manifest` â€” default L2, floor L1, nunca L0.
**Auth:** segÃºn `EffectiveRisk` (L1 auto / L2 verbal).
**Requisito:** `ExecutableRegistry` + `ApplicationAutomationManifest` vÃ¡lido que autorice selector + acciÃ³n.

**Input comÃºn:**

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["window_id", "selector"],
  "properties": {
    "window_id": { "type": "string", "pattern": "^win_[A-Za-z0-9_-]+$" },
    "selector": { "type": "object" },
    "control_id": { "type": "string", "maxLength": 64 },
    "value": { "type": "string", "maxLength": 4096 }
  }
}
```

`value` solo aplica a `ui.set_value`. Sin manifest → `POLICY_DENIED` / `manifest_missing`. Tras ejecución: verificación obligatoria vía `ActionVerifier` (F12); `ACTION_EXECUTED_UNVERIFIED` ≠ éxito pleno. Sensibles → `SENSITIVE_INPUT_DENIED`. Resolver revalida elemento; diálogo inesperado → `UNEXPECTED_DIALOG`.

---

### 6.8 `task.run_registered`

**Estado:** **DEFERRED / REGISTERED_NOT_IMPLEMENTED** (Phase 10). Permanece en el catálogo canónico; `capability-matrix` reporta `DEFERRED` / `NOT_IMPLEMENTED` (no `POLICY_DENIED`). No eliminar este esquema. No hay handler en el broker conversacional.

**DescripciÃ³n:** Ejecuta una tarea PowerShell/proceso plantillada. El modelo solo elige `taskId` y parÃ¡metros tipados.
**Risk:** L1 por defecto (L2 si el registro lo indica)

**Input:**

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["task_id", "timeout_seconds"],
  "properties": {
    "task_id": {
      "type": "string",
      "enum": [
        "list_processes",
        "get_service_status",
        "restart_dev_server",
        "open_firewall_status"
      ]
    },
    "parameters": {
      "type": "object",
      "additionalProperties": {
        "type": ["string", "number", "boolean"]
      }
    },
    "working_directory_id": { "type": "string" },
    "timeout_seconds": {
      "type": "integer",
      "minimum": 1,
      "maximum": 300
    },
    "dry_run": { "type": "boolean", "default": false }
  }
}
```

**Prohibido en la plantilla:** `; | & && || > >> < \` $( Invoke-Expression iex`.

**Registro ejemplo (config, no prompt):**

```yaml
tasks:
  restart_dev_server:
    risk: L2
    command: "npm"
    args: ["run", "dev:restart"]
    cwd_id: "repo_somnus"
```

---

### 6.9 `cursor.ask`

**DescripciÃ³n:** Pregunta a un perfil Cursor; stream de respuesta al core. No muta el filesystem salvo que en Fase 2 se aÃ±adan modos write (fuera de MVP).
**Risk:** L0
**Perfiles:** `general` | `repo`

**Input:**

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["profile", "prompt", "model_policy"],
  "properties": {
    "profile": { "type": "string", "enum": ["general", "repo"] },
    "prompt": { "type": "string", "minLength": 1, "maxLength": 8000 },
    "repo_id": { "type": "string" },
    "graph_snapshot": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "commit": { "type": "string" },
        "graph_hash": { "type": "string" }
      }
    },
    "context_attachments": {
      "type": "array",
      "maxItems": 20,
      "items": {
        "type": "object",
        "required": ["source", "content"],
        "properties": {
          "source": { "type": "string", "maxLength": 200 },
          "content": { "type": "string", "maxLength": 20000 }
        }
      }
    },
    "model_policy": {
      "oneOf": [
        {
          "type": "object",
          "additionalProperties": false,
          "required": ["strategy"],
          "properties": {
            "strategy": { "const": "router" },
            "optimize_for": {
              "type": "string",
              "enum": ["cost", "balanced", "intelligence"]
            }
          }
        },
        {
          "type": "object",
          "additionalProperties": false,
          "required": ["strategy", "model_id"],
          "properties": {
            "strategy": { "const": "fixed" },
            "model_id": { "type": "string" }
          }
        }
      ]
    },
    "max_duration_seconds": {
      "type": "integer",
      "minimum": 10,
      "maximum": 600,
      "default": 180
    }
  }
}
```

**Reglas:**

- `profile=general` â‡’ ignorar `repo_id`; workspace vacÃ­o.
- `profile=repo` â‡’ `repo_id` obligatorio; sandbox; sin tools Windows.
- Adjuntos marcados `untrusted_data` en el prompt ensamblado.
- Receipt incluye `run_id`, `model_id`, `duration_ms`, `finish_reason`.

**Ejemplo general:**

```json
{
  "profile": "general",
  "prompt": "Explica OAuth a alto nivel en espaÃ±ol.",
  "model_policy": { "strategy": "router", "optimize_for": "balanced" }
}
```

**Ejemplo repo:**

```json
{
  "profile": "repo",
  "repo_id": "somnus",
  "prompt": "Â¿CÃ³mo se autentican los administradores? Usa el grafo adjunto.",
  "graph_snapshot": { "commit": "a13c5e7", "graph_hash": "sha256:abc" },
  "model_policy": { "strategy": "router", "optimize_for": "balanced" }
}
```

---

### 6.10 `cursor.run.cancel`

**DescripciÃ³n:** Cancela un run Cursor activo.
**Risk:** L1 (siempre permitido)
**Undo:** no revierte side-effects ya aplicados dentro del sandbox del agente

**Input:**

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["run_id"],
  "properties": {
    "run_id": { "type": "string", "minLength": 1, "maxLength": 128 }
  }
}
```

---

### 6.11 `obsidian.search`

**DescripciÃ³n:** Busca en carpetas permitidas del vault Markdown (human memory).
**Risk:** L0
**Notas:** Domain: MemorySearch. No requiere Obsidian instalado. Resultados no se envÃ­an a Cursor hasta construir un `ContextPack`.

**Input:**

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["query"],
  "properties": {
    "query": { "type": "string", "minLength": 1, "maxLength": 200 },
    "scopes": {
      "type": "array",
      "items": { "type": "string", "pattern": "^(Inbox|Projects|Decisions|Procedures|Ideas|Summaries|Daily|Archive|Jarvis)(/.*)?$" }
    },
    "note_types": { "type": "array", "items": { "type": "string" } },
    "max_results": { "type": "integer", "minimum": 1, "maximum": 50, "default": 10 },
    "max_snippet_chars": { "type": "integer", "minimum": 40, "maximum": 2000, "default": 400 },
    "sensitivity_ceiling": { "type": "string", "enum": ["normal", "private", "restricted"], "default": "normal" }
  }
}
```

---

### 6.12 `obsidian.note.propose`

**DescripciÃ³n:** Genera un `MemoryProposal` (create_note o append_managed_section) sin escribir.
**Risk:** L0
**Output:** proposal_id + preview + `requires_confirmation` implÃ­cito para upsert L2.

**Input:**

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["operation", "summary_seed"],
  "properties": {
    "operation": { "type": "string", "enum": ["create_note", "append_managed_section"] },
    "note_type": { "type": "string", "enum": ["project", "decision", "procedure", "idea", "summary", "reference"] },
    "title": { "type": "string", "maxLength": 200 },
    "summary_seed": { "type": "string", "minLength": 1, "maxLength": 4000 },
    "candidate_folder": { "type": "string", "maxLength": 256 },
    "target_note_id": { "type": "string" },
    "managed_block_id": { "type": "string", "maxLength": 64 },
    "sensitivity": { "type": "string", "enum": ["normal", "private", "restricted"], "default": "normal" },
    "source": { "type": "string", "enum": ["user_explicit", "jarvis_summary"], "default": "user_explicit" }
  }
}
```

---

### 6.12a `obsidian.note.read` (Fase 5)

**DescripciÃ³n:** Lee metadatos y/o contenido de una nota **localmente** dentro de scopes autorizados.
**Risk:** L0
**PolÃ­tica:** L0 â‰  liberar a Cursor. La liberaciÃ³n requiere `ContextPack` / Policy aparte. `restricted` no devuelve body.

**Input:**

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["note_id"],
  "properties": {
    "note_id": { "type": "string" },
    "include_body": { "type": "boolean", "default": false }
  }
}
```

---

### 6.12b `obsidian.note.open` (Fase 5)

**DescripciÃ³n:** Abre una nota en Obsidian vÃ­a URI tipada construida por Jarvis (best-effort).
**Risk:** L1
**Notas:** Sin Obsidian â†’ status tipado; la nota sigue existiendo en Markdown.

**Input:**

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["note_id"],
  "properties": {
    "note_id": { "type": "string" }
  }
}
```

---

### 6.13 `obsidian.note.upsert`

**DescripciÃ³n:** Ejecuta un `MemoryProposal` previamente confirmado (commit atÃ³mico Markdown).
**Risk:** L2
**Auth:** verbal
**Undo:** vÃ­a `action.undo` si el create/append es reversible

**SemÃ¡ntica Fase 5 (restringida):** NO acepta body libre ni path absoluto de Cursor. Solo:

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["proposal_id"],
  "properties": {
    "proposal_id": { "type": "string" }
  }
}
```

Operaciones internas permitidas: `create_note`, `append_managed_section`.
Rechaza: replace_entire_note, delete, rename, move, bulk_write, path fuera del vault, hash mismatch (`MEMORY_TARGET_CHANGED`).

---

### 6.14 `graphify.query`

**DescripciÃ³n:** Consulta el grafo estructural derivado de un proyecto registrado (`ProjectRegistry`).
**Risk:** L0
**Auth:** Auto

**Dominio interno:** `CodeGraphService` / `GraphContextPack` (no se registran Tool IDs `graph.*` ni aliases `graphify.explain` / `graphify.path` / `graphify.refresh`).

**Identidad:** `repo_id` == `project_id` (1:1). Cursor solo conoce ids de proyecto, nunca paths arbitrarios.

**Operaciones administrativas fuera de esta tool:** `graph-build` / `graph-update` / `graph-verify` vÃ­a CLI diagnÃ³stica. `graphify.refresh` **no** estÃ¡ registrada.

**Input:**

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["repo_id", "operation"],
  "properties": {
    "repo_id": { "type": "string", "minLength": 1, "maxLength": 64 },
    "operation": {
      "type": "string",
      "enum": ["query", "path", "explain", "neighbors", "dependents", "status"]
    },
    "query": { "type": "string", "minLength": 1, "maxLength": 500 },
    "target": { "type": "string", "maxLength": 500 },
    "max_nodes": { "type": "integer", "minimum": 1, "maximum": 100, "default": 24 },
    "max_edges": { "type": "integer", "minimum": 1, "maximum": 200, "default": 40 },
    "budget_chars": { "type": "integer", "minimum": 256, "maximum": 20000, "default": 6000 },
    "include_inferred": { "type": "boolean", "default": true },
    "include_ambiguous": { "type": "boolean", "default": false },
    "allow_stale": { "type": "boolean", "default": false },
    "undirected": { "type": "boolean", "default": true },
    "require_commit": {
      "type": "string",
      "pattern": "^[a-fA-F0-9]{7,40}$"
    }
  }
}
```

**SemÃ¡ntica por operation:**

| operation | `query` | `target` |
|-----------|---------|----------|
| `query` | texto de bÃºsqueda | opcional |
| `explain` | label/id del nodo | opcional |
| `path` | nodo origen | nodo destino (requerido) |
| `neighbors` | label/id | opcional |
| `dependents` | label/id | opcional |
| `status` | omitible | omitible |

**Errores:** `PROJECT_NOT_REGISTERED`, `GRAPHIFY_RUNTIME_NOT_INSTALLED` / `DEPENDENCY_DOWN`, `GRAPH_MISSING` / `NOT_FOUND`, `GRAPH_STALE` / `CONTEXT_STALE`, `GRAPH_INVALID`, `PATH_ESCAPE` (si se intenta path de filesystem), `CANCELLED`, `TIMEOUT`.

**Notas:**

- Lectura L0 â‰  liberaciÃ³n automÃ¡tica de cÃ³digo a Cursor. La liberaciÃ³n pasa por `GraphContextBuilder` / `SourceSnippetService`.
- Relaciones `INFERRED` se etiquetan; `AMBIGUOUS` se excluyen del ContextPack por defecto.
- Output de Graphify / `graph.json` se trata como datos derivados no confiables.

---

### 6.14b `developer.plan.request`

**DescripciÃ³n:** Solicita un plan de cambio read-only para un proyecto registrado (`DeveloperProjectManifest`).
**Risk:** L0
**Auth:** Auto

**Input:**

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["project_id", "request"],
  "properties": {
    "project_id": { "type": "string", "minLength": 1, "maxLength": 64 },
    "request": { "type": "string", "minLength": 1, "maxLength": 4000 },
    "planner_model": { "type": "string", "maxLength": 128 },
    "allow_stale_graph": { "type": "boolean", "default": false }
  }
}
```

**Output:** metadata de `DeveloperSession` + `ChangePlan` (sin source completo, sin prompts).
**Errores:** `PROJECT_NOT_REGISTERED`, `DEVELOPMENT_DISABLED`, `GRAPH_MISSING` / `GRAPH_STALE`, `VALIDATION_ERROR`.

**Notas:**

- No crea worktree, ScopeGrant ni escritura.
- Planner usa Ãºnicamente GraphContextPack + SourceSnippetService.
- `settingSources: []`; cwd = agent workspace desechable.

### 6.14c `developer.session.approve`

**DescripciÃ³n:** Aprueba un `ChangePlan` y concede un `DevelopmentScopeGrant` L2 para materializar patches vÃ­a Jarvis.
**Risk:** L2
**Auth:** verbal

**Input:**

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["session_id", "change_plan_id", "plan_hash"],
  "properties": {
    "session_id": { "type": "string", "minLength": 1, "maxLength": 64 },
    "change_plan_id": { "type": "string", "minLength": 1, "maxLength": 64 },
    "plan_hash": { "type": "string", "minLength": 16, "maxLength": 128 },
    "command_ids": {
      "type": "array",
      "items": { "type": "string", "maxLength": 64 },
      "maxItems": 16
    }
  }
}
```

**Challenge ejemplo:** `confirmo developer.session.approve`

**Binding:** `argument_hash` cubre `session_id` + `change_plan_id` + `plan_hash` (+ `command_ids` si se envÃ­an). Cualquier divergencia invalida la autorizaciÃ³n.

**Notas:**

- No creado por Cursor; solo usuario / API / CLI con confirmaciÃ³n.
- Tras aprobar, Jarvis crea worktree; Cursor **nunca** escribe el worktree directamente.
- Commit / merge / push **no** forman parte de esta autorizaciÃ³n.

### 6.15 `action.undo`

**DescripciÃ³n:** Ejecuta la receta de undo de una acciÃ³n previa vÃ­a `ActionRegistry`.
**Risk:** L2
**Auth:** verbal
**Notas Fase 5:** Para MemoryCommits despacha a `MemoryUndoHandler` (create delete_created_file / update restore snapshot). Sin `memory.undo` alias.

**Input:**

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["action_id"],
  "properties": {
    "action_id": {
      "type": "string",
      "pattern": "^act_[A-Za-z0-9_-]+$"
    }
  }
}
```

**Estrategias soportadas MVP:**

| Strategy | Efecto |
|---|---|
| `restore_snapshot` | Reescribe archivo/nota al snapshot |
| `restore_volume` | Vuelve nivel de audio |
| `restore_focus` | Best-effort foco previo |
| `delete_created_file` | Borra archivo solo si hash==creado por Jarvis (Ãºnica excepciÃ³n de delete) |

Si no hay estrategia o expirÃ³: `POLICY_DENIED` / `NOT_FOUND`.

**Challenge ejemplo:** `confirmo deshacer nota de riesgos`

---

### 6.16 `browser.search`

**Descripción:** Descubre candidatos vía DirectSourceResolver y/o providers públicos (DDG HTML → Brave → Bing). No libera HTML del SERP a Cursor.
**Risk:** L0
**Auth:** auto

**Input:**

`json
{
  type: object,
  additionalProperties: false,
  required: [query],
  properties: {
    query: { type: string, minLength: 1, maxLength: 500 },
    preferred_domains: {
      type: array,
      items: { type: string, maxLength: 253 },
      maxItems: 8
    },
    freshness: { type: boolean, default: false },
    max_results: { type: integer, minimum: 1, maximum: 8, default: 8 },
    session_id: { type: string, minLength: 1, maxLength: 64 }
  }
}
`

**Errores canónicos:** SEARCH_PROVIDER_BLOCKED, NETWORK_UNAVAILABLE, BUDGET_EXCEEDED, SESSION_NOT_FOUND.

**Notas:** Snippets son discovery-only. Cursor no elige provider URL, selector, headers, user-agent, proxy ni JS. CAPTCHA → bloqueo sin evasión.

### 6.17 `browser.read`

**Descripción:** Extrae contenido estructurado de la página actual (o de URLs ya abiertas en la sesión) y construye un WebContextPack.
**Risk:** L0
**Auth:** auto

**Input:**

`json
{
  type: object,
  additionalProperties: false,
  properties: {
    session_id: { type: string, minLength: 1, maxLength: 64 },
    page_id: { type: string, minLength: 1, maxLength: 64 },
    max_chars: { type: integer, minimum: 256, maximum: 20000, default: 8000 }
  }
}
`

**Notas:** Todo contenido es UNTRUSTED_EXTERNAL_CONTENT. Secret scan previo. Sin DOM completo, cookies, headers auth ni storage state.

### 6.18 `browser.find`

**Descripción:** Busca texto dentro de la página actual de la sesión browser.
**Risk:** L0
**Auth:** auto

**Input:**

`json
{
  type: object,
  additionalProperties: false,
  required: [query],
  properties: {
    query: { type: string, minLength: 1, maxLength: 200 },
    session_id: { type: string, minLength: 1, maxLength: 64 },
    max_matches: { type: integer, minimum: 1, maximum: 50, default: 20 }
  }
}
`

### 6.19 `browser.open`

**Descripción:** Navega a una URL pública autorizada bajo NavigationPolicy.
**Risk:** L1
**Auth:** auto

**Input:**

`json
{
  type: object,
  additionalProperties: false,
  required: [url],
  properties: {
    url: { type: string, minLength: 8, maxLength: 2048 },
    session_id: { type: string, minLength: 1, maxLength: 64 }
  }
}
`

**Errores canónicos:** NAVIGATION_PRIVATE_ADDRESS_DENIED, NAVIGATION_PORT_DENIED, NAVIGATION_SCHEME_DENIED, AUTHENTICATED_BROWSER_UNSUPPORTED, NETWORK_UNAVAILABLE, BUDGET_EXCEEDED.

**Notas:** Cada redirect se revalida. Solo puertos 80/443. Sin perfiles personales. Sin login. Descargas → quarantine-only.

### 6.20 `vision.inspect`

**Descripción:** Inspecciona una ventana autorizada bajo ScreenCapturePolicy. Prefiere respuesta estructural UIA cuando la pregunta lo permite; de lo contrario captura snapshot y construye VisualContextPack (UNTRUSTED_VISUAL_CONTENT).
**Risk:** L1
**Auth:** auto

**Input schema:**

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["session_id", "purpose"],
  "properties": {
    "session_id": { "type": "string", "minLength": 1, "maxLength": 64 },
    "purpose": { "type": "string", "minLength": 1, "maxLength": 500 },
    "window_id": { "type": "string", "minLength": 1, "maxLength": 64 },
    "include_uia": { "type": "boolean", "default": true },
    "release_to_ai": { "type": "boolean", "default": false },
    "max_image_dimension": { "type": "integer", "minimum": 64, "maximum": 4096, "default": 1280 },
    "image_quality": { "type": "integer", "minimum": 10, "maximum": 100, "default": 85 },
    "detect_change": { "type": "boolean", "default": false },
    "run_analysis": { "type": "boolean" },
    "run_grounding": { "type": "boolean", "default": true },
    "model_id": { "type": "string", "maxLength": 128 }
  }
}
```

**Campos prohibidos (broker/API):** `hwnd`, `coordinates`, `region`, `monitor`, `screen`, `click`, `mouse`, `keyboard`, `executable_path`, `js`, `headers`, `proxy`.

**Errores canónicos:** SENSITIVE_WINDOW_DENIED, ELEVATED_TARGET_DENIED, CAPTURE_TARGET_CHANGED, MODEL_VISION_CAPABILITY_UNKNOWN, NO_MEANINGFUL_VISUAL_CHANGE, VISUAL_RATE_LIMIT_EXCEEDED, IMAGE_TOO_LARGE, UIA_SUFFICIENT.

**Notas:** `release_to_ai` requiere capability verificada. Grounding correlaciona observaciones con UIA; no invoca `ui.invoke`. SQLite persiste solo metadatos (hash, dims, backend_id).

---

## 7. Envelope comÃºn de invocaciÃ³n

Toda tool se invoca como:

```json
{
  "requestId": "req_01...",
  "sessionId": "ses_01...",
  "tool": "obsidian.note.upsert",
  "risk": "L2",
  "arguments": { },
  "idempotencyKey": "idem_01...",
  "confirmation": {
    "confirmationId": "cnf_01...",
    "argumentHash": "sha256:..."
  },
  "deadlineMs": 30000,
  "dryRun": false
}
```

---

## 8. Decisiones

| DecisiÃ³n | Motivo | Descartada |
|---|---|---|
| Fusionar asks Cursor en una tool + profile | Mantener cupo 15 | Dos tools separadas + quitar volumen |
| `app.close_safe` L2 | Riesgo de pÃ©rdida | Cierre L1 |
| Enum ilustrativo de apps/tasks | Claridad | Path libre â€œpor flexibilidadâ€ |
| Sin `graphify.update` en cupo MVP | Soft-integration | Forzar watch en MVP |

---

## 9. Riesgos y casos lÃ­mite

- Enum de `executable_id` desactualizado â†’ fallar con mensaje â€œapp no registradaâ€.
- `cursor.ask` repo sin sandbox por bug â†’ prueba ACCEPTANCE + deny-by-default.
- Undo concurrente de la misma acciÃ³n â†’ idempotency; segunda call no-op o error claro.
- `file.search` query demasiado amplia â†’ hard limit + timeout.

---

## 10. Dependencias

PERMISSIONS, SECURITY_MODEL, ARCHITECTURE, MEMORY_POLICY, ACCEPTANCE_CRITERIA, PRODUCT_SPEC.

---

## 11. Preguntas pendientes

1. Lista final de `executable_id` del primer instalador.
2. Â¿`replace-file` se permite en MVP o solo section modes?
3. Â¿Se expone `dryRun` a voz o solo a UI/dev?

---

## 12. Criterios de aprobaciÃ³n

- [ ] Exactamente 15 tools de broker documentadas.
- [ ] Cada una tiene risk, schema, errores y undo.
- [ ] Ninguna tool prohibida aparece como implementable.
- [ ] ExcepciÃ³n `delete_created_file` explÃ­cita.
- [ ] Coherente con PERMISSIONS Â§5â€“6.

---

## 13. Historial

| Fecha | Cambio |
|---|---|
| 2026-08-06 | CreaciÃ³n inicial Fase 0 |
| 2026-08-07 | ExtensiÃ³n Fase 4: `window.active`, `audio.volume.get`, `ui.*` (ADR-0021) |
| 2026-08-07 | ExtensiÃ³n Fase 5: `obsidian.note.read/open`; upsert restringido a proposals (ADR-0027) |
