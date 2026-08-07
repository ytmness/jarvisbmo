# TOOL_CATALOG.md — Catálogo de herramientas MVP

**Estado:** Normativo (Fase 0)  
**Propietario:** ArchStack LLC  
**Última revisión:** 2026-08-06  
**Conteo MVP:** 15 herramientas + 2 controles de sesión

---

## 1. Propósito

Inventario cerrado y tipado de lo que el broker puede ejecutar en el MVP. Si no está aquí, **no existe** para el modelo. Añadir una herramienta requiere actualizar este documento, PERMISSIONS y ACCEPTANCE_CRITERIA antes del código.

---

## 2. Alcance

- 15 tools del broker.
- Controles de sesión (no cuentan en el cupo 12–15).
- Schemas de entrada, recibos, errores, undo y ejemplos JSON.
- Perfiles de `cursor.ask`.

---

## 3. Fuera de alcance

- Herramientas Fase 2+ (Playwright, VS Code extension API, subagentes write, graphify.update automático, etc.).
- `powershell.raw`, `input.click`, `vision.*`, `git.push`, `files.delete`.

---

## 4. Convenciones

- Nombres: `dominio.accion` en `snake` / puntos.
- `additionalProperties: false` en todos los schemas de args.
- El broker **revalida** `risk` según este catálogo; el valor del modelo se ignora si diverge.
- Ids: `win_*`, `act_*`, `ses_*` con charset `[A-Za-z0-9_-]+`.
- Errores comunes: `VALIDATION_ERROR`, `POLICY_DENIED`, `CONTEXT_STALE`, `NOT_FOUND`, `TIMEOUT`, `DEPENDENCY_DOWN`, `CANCELLED`, `SECURITY_VIOLATION`.

### Controles de sesión (fuera del cupo)

| Nombre | Descripción |
|---|---|
| `system.get_status` | Salud de audio, broker, sqlite, cursor adapter, obsidian path |
| `audio.stop` | Corta TTS, cancela pending, cancela cursor runs |

---

## 5. Resumen de las 15 + extensiones Fase 4

Las **15 tools de producto** originales permanecen estables. Fase 4 **extiende** el catálogo con capabilities Windows/UIA/volumen de lectura; no renombra ni crea aliases `windows.*`.

| # | Tool | Risk | Auth | Notas |
|---|---|---|---|---|
| 1 | `window.list` | L0 | Auto | Canónica F0 |
| 2 | `window.focus` | L1 | Auto | Canónica F0 |
| 3 | `app.open` | L1 | Auto | Canónica F0 |
| 4 | `app.close_safe` | L2 | Verbal | Canónica F0 |
| 5 | `file.search` | L0 | Auto | Canónica F0 |
| 6 | `file.open` | L1 | Auto | Canónica F0 |
| 7 | `audio.volume.set` | L1 | Auto | Canónica F0 |
| 8 | `task.run_registered` | L1/L2 | Según task | Canónica F0 |
| 9 | `cursor.ask` | L0 | Auto | Canónica F0 |
| 10 | `cursor.run.cancel` | L1 | Auto | Canónica F0 |
| 11 | `obsidian.search` | L0 | Auto | Canónica F0 |
| 12 | `obsidian.note.propose` | L0 | Auto | Canónica F0 |
| 13 | `obsidian.note.upsert` | L2 | Verbal | Canónica F0 |
| 14 | `graphify.query` | L0 | Auto | Canónica F0 |
| 15 | `action.undo` | L2 | Verbal | Canónica F0 |

### 5.0 Extensiones Windows / UI Automation (Fase 4)

> **ADR-0021:** ids canónicos F0 se conservan. Los nombres `windows.*` del brief de Fase 4 son conceptuales. Las mutaciones UIA tienen riesgo gobernado por manifest (`default L2`, piso `L1`, sin L0).

| Tool | Risk | Auth | Notas |
|---|---|---|---|
| `window.active` | L0 | Auto | Ventana foreground |
| `audio.volume.get` | L0 | Auto | Lectura master volume |
| `ui.inspect` | L0 | Auto | Árbol UIA acotado y sanitizado |
| `ui.find` | L0 | Auto | Resolución de selector estructurado |
| `ui.invoke` | manifest (default L2, floor L1) | Según EffectiveRisk | Solo si manifest autoriza |
| `ui.set_value` | manifest (default L2, floor L1) | Según EffectiveRisk | Nunca password/credential |
| `ui.select` | manifest (default L2, floor L1) | Según EffectiveRisk | |
| `ui.toggle` | manifest (default L2, floor L1) | Según EffectiveRisk | |

Sin `ApplicationAutomationManifest` aplicable → `DENY`. Cursor nunca propone ni modifica `risk_level`.

### 5.0b Extensiones Memory / Obsidian (Fase 5)

> **ADR-0027:** el dominio interno es `Memory*`; los Tool IDs canónicos permanecen `obsidian.*` + `action.undo`. Los nombres `memory.*` del brief son conceptuales (HTTP/CLI/eventos pueden usarlos). Sin aliases tool.

| Tool | Risk | Auth | Notas |
|---|---|---|---|
| `obsidian.note.read` | L0 | Auto | Lectura local en scopes; **no** libera a Cursor |
| `obsidian.note.open` | L1 | Auto | Abre nota vía URI builder tipado (UX) |

Semántica reforzada:

- `obsidian.search` → búsqueda local; snippets pueden alimentar un `ContextPack` bajo Policy.
- `obsidian.note.propose` → crea `MemoryProposal` (no escribe).
- `obsidian.note.upsert` → solo ejecuta un proposal confirmado; operaciones `create_note` \| `append_managed_section`.
- `action.undo` → undo transversal; despacha a `MemoryUndoHandler` cuando el `action_id` es un MemoryCommit.

### 5.1 Tools diagnósticas de Fase 1 (fuera del cupo de 15)

> **ADR-0002:** namespace `diagnostics.*` para desarrollo y pruebas. No cuentan en el cupo de producto. Deshabilitables por configuración en fases posteriores. Implementadas en Fase 1 junto con controles de sesión.

| Tool | Risk | Notas |
|---|---|---|
| `system.get_status` | L0 | Control de sesión / health |
| `audio.stop` | L1 | Control de sesión |
| `diagnostics.echo` | L0 | Dev-only |
| `diagnostics.wait` | L0 | Dev-only / timeouts |
| `diagnostics.fail` | L0 | Dev-only |
| `diagnostics.require_confirmation` | L2 | Dev-only / flujo L2 |

Las 15 tools de producto **no** están implementadas en Fase 1 (salvo los controles de sesión listados).

---

## 6. Definiciones

### 6.1 `window.list`

**Descripción:** Enumera ventanas de nivel superior visibles en la sesión actual.  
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
      "title": "Somnus — Visual Studio Code",
      "process_name": "Code.exe",
      "pid": 4521
    }
  ]
}
```

---

### 6.2 `window.focus`

**Descripción:** Enfoca una ventana por ID efímero obtenido vía `window.list`.  
**Risk:** L1  
**Undo:** restaurar `previous_window_id` si se capturó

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
  "expected_title": "Somnus — Visual Studio Code"
}
```

---

### 6.3 `app.open`

**Descripción:** Inicia una aplicación registrada.  
**Risk:** L1  
**Undo:** no automático (cerrar requiere `app.close_safe`)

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

**Descripción:** Intenta cerrar una app/ventana de forma segura. No fuerza kill `-Force` en MVP.  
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

**Descripción:** Busca archivos bajo roots allowlisted.  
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

**Descripción:** Abre un archivo con el handler del sistema o app registrada, solo si la ruta canónica está bajo root allowlisted.  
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

**Descripción:** Ajusta el volumen de salida por defecto.  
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

**Política extra:** saltos absolutos que suban más de +30 puntos en una sola acción pueden requerir L2 en config futura; MVP: cap hard 100, soft warning en UI si > 85.

---

### 6.7a `window.active` (Fase 4)

**Descripción:** Devuelve la ventana foreground actual como `WindowRef` sanitizado.  
**Risk:** L0  
**Undo:** no

**Input:** `{}` (sin propiedades).

**Resultado:** un `WindowRef` o `null` si no hay ventana usable. Incluye `window_id`, `pid`, `process_name`, `executable_id` si se resuelve, flags de visibilidad/foreground; **no** HWND crudo hacia Cursor ni título completo sensible.

---

### 6.7b `audio.volume.get` (Fase 4)

**Descripción:** Lee el volumen master y estado mute del endpoint de salida por defecto.  
**Risk:** L0  
**Undo:** no

**Input:** `{}`.

**Resultado:** `{ "level": 0-100, "muted": boolean }`.

---

### 6.7c `ui.inspect` (Fase 4)

**Descripción:** Inspecciona un subárbol UIA acotado de una ventana.  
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

**Política:** controles `IsPassword` / credential → `sensitive=true` sin valores. Nunca se lee `ValuePattern` de password. No se persiste el árbol completo.

---

### 6.7d `ui.find` (Fase 4)

**Descripción:** Resuelve un `UISelector` estructurado dentro de una ventana.  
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

**Errores:** `UIA_ELEMENT_NOT_FOUND` (0), `UIA_ELEMENT_AMBIGUOUS` (>1). Nunca first-match automático.

---

### 6.7e Acciones UIA mutantes (Fase 4)

Tools: `ui.invoke`, `ui.set_value`, `ui.select`, `ui.toggle`.

**Risk mode:** `manifest` — default L2, floor L1, nunca L0.  
**Auth:** según `EffectiveRisk` (L1 auto / L2 verbal).  
**Requisito:** `ExecutableRegistry` + `ApplicationAutomationManifest` válido que autorice selector + acción.

**Input común:**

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

`value` solo aplica a `ui.set_value`. Sin manifest → `POLICY_DENIED` / `manifest_missing`. Tras ejecución: verificación obligatoria; `unverified` ≠ éxito.

---

### 6.8 `task.run_registered`

**Descripción:** Ejecuta una tarea PowerShell/proceso plantillada. El modelo solo elige `taskId` y parámetros tipados.  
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

**Descripción:** Pregunta a un perfil Cursor; stream de respuesta al core. No muta el filesystem salvo que en Fase 2 se añadan modos write (fuera de MVP).  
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

- `profile=general` ⇒ ignorar `repo_id`; workspace vacío.
- `profile=repo` ⇒ `repo_id` obligatorio; sandbox; sin tools Windows.
- Adjuntos marcados `untrusted_data` en el prompt ensamblado.
- Receipt incluye `run_id`, `model_id`, `duration_ms`, `finish_reason`.

**Ejemplo general:**

```json
{
  "profile": "general",
  "prompt": "Explica OAuth a alto nivel en español.",
  "model_policy": { "strategy": "router", "optimize_for": "balanced" }
}
```

**Ejemplo repo:**

```json
{
  "profile": "repo",
  "repo_id": "somnus",
  "prompt": "¿Cómo se autentican los administradores? Usa el grafo adjunto.",
  "graph_snapshot": { "commit": "a13c5e7", "graph_hash": "sha256:abc" },
  "model_policy": { "strategy": "router", "optimize_for": "balanced" }
}
```

---

### 6.10 `cursor.run.cancel`

**Descripción:** Cancela un run Cursor activo.  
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

**Descripción:** Busca en carpetas permitidas del vault Markdown (human memory).  
**Risk:** L0  
**Notas:** Domain: MemorySearch. No requiere Obsidian instalado. Resultados no se envían a Cursor hasta construir un `ContextPack`.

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

**Descripción:** Genera un `MemoryProposal` (create_note o append_managed_section) sin escribir.  
**Risk:** L0  
**Output:** proposal_id + preview + `requires_confirmation` implícito para upsert L2.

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

**Descripción:** Lee metadatos y/o contenido de una nota **localmente** dentro de scopes autorizados.  
**Risk:** L0  
**Política:** L0 ≠ liberar a Cursor. La liberación requiere `ContextPack` / Policy aparte. `restricted` no devuelve body.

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

**Descripción:** Abre una nota en Obsidian vía URI tipada construida por Jarvis (best-effort).  
**Risk:** L1  
**Notas:** Sin Obsidian → status tipado; la nota sigue existiendo en Markdown.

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

**Descripción:** Ejecuta un `MemoryProposal` previamente confirmado (commit atómico Markdown).  
**Risk:** L2  
**Auth:** verbal  
**Undo:** vía `action.undo` si el create/append es reversible

**Semántica Fase 5 (restringida):** NO acepta body libre ni path absoluto de Cursor. Solo:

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

**Descripción:** Consulta el grafo estructural derivado de un proyecto registrado (`ProjectRegistry`).  
**Risk:** L0  
**Auth:** Auto  

**Dominio interno:** `CodeGraphService` / `GraphContextPack` (no se registran Tool IDs `graph.*` ni aliases `graphify.explain` / `graphify.path` / `graphify.refresh`).

**Identidad:** `repo_id` == `project_id` (1:1). Cursor solo conoce ids de proyecto, nunca paths arbitrarios.

**Operaciones administrativas fuera de esta tool:** `graph-build` / `graph-update` / `graph-verify` vía CLI diagnóstica. `graphify.refresh` **no** está registrada.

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

**Semántica por operation:**

| operation | `query` | `target` |
|-----------|---------|----------|
| `query` | texto de búsqueda | opcional |
| `explain` | label/id del nodo | opcional |
| `path` | nodo origen | nodo destino (requerido) |
| `neighbors` | label/id | opcional |
| `dependents` | label/id | opcional |
| `status` | omitible | omitible |

**Errores:** `PROJECT_NOT_REGISTERED`, `GRAPHIFY_RUNTIME_NOT_INSTALLED` / `DEPENDENCY_DOWN`, `GRAPH_MISSING` / `NOT_FOUND`, `GRAPH_STALE` / `CONTEXT_STALE`, `GRAPH_INVALID`, `PATH_ESCAPE` (si se intenta path de filesystem), `CANCELLED`, `TIMEOUT`.

**Notas:**

- Lectura L0 ≠ liberación automática de código a Cursor. La liberación pasa por `GraphContextBuilder` / `SourceSnippetService`.
- Relaciones `INFERRED` se etiquetan; `AMBIGUOUS` se excluyen del ContextPack por defecto.
- Output de Graphify / `graph.json` se trata como datos derivados no confiables.

---

### 6.15 `action.undo`

**Descripción:** Ejecuta la receta de undo de una acción previa vía `ActionRegistry`.  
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
| `delete_created_file` | Borra archivo solo si hash==creado por Jarvis (única excepción de delete) |

Si no hay estrategia o expiró: `POLICY_DENIED` / `NOT_FOUND`.

**Challenge ejemplo:** `confirmo deshacer nota de riesgos`

---

## 7. Envelope común de invocación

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

| Decisión | Motivo | Descartada |
|---|---|---|
| Fusionar asks Cursor en una tool + profile | Mantener cupo 15 | Dos tools separadas + quitar volumen |
| `app.close_safe` L2 | Riesgo de pérdida | Cierre L1 |
| Enum ilustrativo de apps/tasks | Claridad | Path libre “por flexibilidad” |
| Sin `graphify.update` en cupo MVP | Soft-integration | Forzar watch en MVP |

---

## 9. Riesgos y casos límite

- Enum de `executable_id` desactualizado → fallar con mensaje “app no registrada”.
- `cursor.ask` repo sin sandbox por bug → prueba ACCEPTANCE + deny-by-default.
- Undo concurrente de la misma acción → idempotency; segunda call no-op o error claro.
- `file.search` query demasiado amplia → hard limit + timeout.

---

## 10. Dependencias

PERMISSIONS, SECURITY_MODEL, ARCHITECTURE, MEMORY_POLICY, ACCEPTANCE_CRITERIA, PRODUCT_SPEC.

---

## 11. Preguntas pendientes

1. Lista final de `executable_id` del primer instalador.
2. ¿`replace-file` se permite en MVP o solo section modes?
3. ¿Se expone `dryRun` a voz o solo a UI/dev?

---

## 12. Criterios de aprobación

- [ ] Exactamente 15 tools de broker documentadas.
- [ ] Cada una tiene risk, schema, errores y undo.
- [ ] Ninguna tool prohibida aparece como implementable.
- [ ] Excepción `delete_created_file` explícita.
- [ ] Coherente con PERMISSIONS §5–6.

---

## 13. Historial

| Fecha | Cambio |
|---|---|
| 2026-08-06 | Creación inicial Fase 0 |
| 2026-08-07 | Extensión Fase 4: `window.active`, `audio.volume.get`, `ui.*` (ADR-0021) |
| 2026-08-07 | Extensión Fase 5: `obsidian.note.read/open`; upsert restringido a proposals (ADR-0027) |
