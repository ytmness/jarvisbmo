# PERMISSIONS.md — Modelo de permisos L0–L4

**Estado:** Normativo (Fase 0)
**Propietario:** ArchStack LLC
**Última revisión:** 2026-08-08

---

## 1. Propósito

Definir qué puede hacer Jarvis automáticamente, qué exige confirmación verbal, qué exige confirmación con botón y qué está prohibido. Este documento cierra la condición de salida de la Fase 0.

---

## 2. Alcance

- Niveles L0–L4.
- Matriz herramienta → nivel → canal de autorización → undo.
- Estructura del challenge y reglas de invalidación.
- Lista de prohibiciones iniciales.
- Controles de sesión siempre permitidos.

---

## 3. Fuera de alcance

- UI exacta de botones (solo requisitos).
- Políticas por rol multi-usuario.
- Implementación del broker UAC (L4 operativo en Fase 3).

---

## 4. Niveles

| Nivel | Nombre | Ejemplos típicos | Autorización | Undo |
|---|---|---|---|---|
| L0 | Lectura contextual | Listar ventanas, buscar archivos/notas, Graphify, proponer nota, ask Cursor (sin mutar repo) | Automática en ámbitos allowlisted | N/A |
| L1 | Acción local reversible | Abrir app, enfocar ventana, abrir archivo, volumen, tareas registradas read/start-dev, cancel Cursor | Automática | Restaurar foco/estado cuando sea posible |
| L2 | Modificación controlada | Cerrar app con posible pérdida, escribir nota, undo de modificación local | Confirmación **verbal contextual** | Snapshot / diff / delete_created_file |
| L3 | Destructiva o externa | Borrado permanente, envío, compra, git push, publicar, instalar | Confirmación **visual/manual**; verbal opcional extra | No garantizado |
| L4 | Privilegiada | Admin, servicios, firewall, credenciales de sistema | UI manual + **UAC** | Procedimiento específico |

L3 y L4 se mantienen conceptualmente separados aunque en el MVP ambos estén **no expuestos** (prohibidos).

---

## 5. Criterios de cierre Fase 0 (respuesta directa)

### 5.1 Automático (sin confirmación)

Todas las herramientas L0 y L1 del catálogo MVP, dentro de allowlists:

- `window.list`
- `window.active`
- `obsidian.search`
- `obsidian.note.propose`
- `obsidian.note.read`
- `graphify.query`
- `browser.search`
- `browser.read`
- `browser.find`
- `browser.open` (L1)
- `cursor.ask`
- `ui.inspect`
- `ui.find`
- `audio.volume.get`
- `app.open`
- `window.focus`
- `audio.volume.set` (dentro de caps)
- `cursor.run.cancel`
- `system.get_status`
- `audio.stop`
- Tools de catálogo F0 **diferidas** (no auto en conversación F10): `file.search`, `file.open`, `task.run_registered` → `DEFERRED` / `REGISTERED_NOT_IMPLEMENTED` en CapabilityRegistry (usar `obsidian.search` para vault)
- Acciones UIA mutantes solo cuando `EffectiveRisk = L1` vía manifest revisado (`ui.invoke`/`ui.select`/`ui.toggle`/`ui.set_value` en fixtures inocuos)
- `obsidian.note.open`

Más controles de sesión: health/status y stop/cancel globales.

### 5.2 Confirmación verbal contextual (L2)

- `app.close_safe`
- `obsidian.note.upsert`
- `action.undo`
- Acciones UIA mutantes con `EffectiveRisk = L2` (default sin downgrade de manifest)

El usuario debe pronunciar (o escribir) el **challenge exacto**, no un “sí” genérico.

### 5.3 Confirmación con botón (L3+)

En el producto objetivo: cualquier L3/L4.
En el MVP: **no hay herramientas L3/L4 registradas**. Si el router detecta intención L3+, responde con rechazo y explicación. No se ofrece bypass verbal.

### 5.4 Completamente prohibido inicialmente

| Prohibición | Notas |
|---|---|
| Borrar archivos/carpetas del usuario | Excepto undo de creación propia (SECURITY_MODEL §10) |
| Vaciar Papelera / format / wipe | — |
| Enviar mensajes, emails, posts | — |
| Compras / checkout | — |
| `git push`, publish, release | — |
| Instalar software / drivers | — |
| Elevar privilegios / UAC persistente | Broker L4 = Fase 3 |
| Shell / PowerShell libre del modelo | Solo `taskId` registrados |
| Mouse/teclado simulados | — |
| Visión de pantalla continua | — |
| Acceso remoto / bind no-loopback | — |
| Leer fuera de repos/vaults/rutas allowlisted | — |
| Modificar `.obsidian/**` o `.git/**` libremente | — |
| Exponer tools Windows a Cursor | — |
| Almacenar audio completo por defecto | — |
| Navegación a localhost / RFC1918 / metadata | Browser Plane NavigationPolicy |
| Perfiles Chrome/Edge personales / storage_state | F8 unauthenticated-first |
| Login, form submit, uploads, cookie tools | Fuera de F8 |
| Playwright MCP / Cursor → Playwright directo | Prohibido |
| Browser Plane para Developer Mode Implementer | Network deny; capability separada futura |
| Visión de pantalla continua / streaming desktop | Snapshot bajo policy; rate budget |
| Coordenadas / región / monitor / hwnd en tools vision | Schema ban; ventana por `window_id` |
| Computer Use / mouse-teclado vía vision | Percepción ≠ acción |
| OCR service / API visión alternativa a Cursor | Prohibido en F9 |
| Release de imagen a Cursor sin capability verificada | Default `UNKNOWN`; solo `VERIFIED_SUPPORTED` |

---

## 6. Matriz MVP (herramientas)

| Tool | Nivel | Auth | Undo strategy |
|---|---|---|---|
| `window.list` | L0 | Auto | — |
| `window.active` | L0 | Auto | — |
| `file.search` | L0 | Auto | — |
| `obsidian.search` | L0 | Auto | — |
| `obsidian.note.propose` | L0 | Auto | — |
| `obsidian.note.read` | L0 | Auto | Lectura local; no libera a Cursor |
| `obsidian.note.open` | L1 | Auto | URI tipada; best-effort |
| `graphify.query` | L0 | Auto | `repo_id` == `project_id`; ops query/path/explain/neighbors/dependents/status; sin `graphify.refresh`; L0 ≠ release completo a Cursor |
| `developer.plan.request` | L0 | Auto | Read-only ChangePlan; sin worktree ni escritura |
| `developer.session.approve` | L2 | Verbal | ScopeGrant ligado a session/plan/hash/command_ids; sin commit/merge/push |
| `browser.search` | L0 | Auto | Discovery pública; evidence vía WebContextPack; sin CAPTCHA bypass |
| `browser.read` | L0 | Auto | Pack sanitizado UNTRUSTED; no DOM/cookies |
| `browser.find` | L0 | Auto | Texto en página actual |
| `browser.open` | L1 | Auto | NavigationPolicy; solo 80/443; sin auth |
| `vision.inspect` | L1 | Auto | ScreenCapturePolicy; UIA-first; `release_to_ai` requiere `VERIFIED_SUPPORTED`; sin coordenadas/hwnd |
| `cursor.ask` | L0 | Auto | — |
| `ui.inspect` | L0 | Auto | — |
| `ui.find` | L0 | Auto | — |
| `audio.volume.get` | L0 | Auto | — |
| `app.open` | L1 | Auto | Best-effort close? no; registrar pid |
| `window.focus` | L1 | Auto | Restaurar foco previo si se capturó |
| `file.open` | L1 | Auto | — |
| `audio.volume.set` | L1 | Auto | Restaurar volumen previo |
| `task.run_registered` | L1* | Auto / L2 si la task lo declara | Según task |
| `cursor.run.cancel` | L1 | Auto (siempre permitido) | — |
| `ui.invoke` / `ui.set_value` / `ui.select` / `ui.toggle` | manifest** | Según EffectiveRisk | Postcondition del manifest; F12: revalidate elemento + DialogGuard; sensibles → deny |
| `app.close_safe` | L2 | Verbal | No recupera docs no guardados; diálogo Save → detener |
| `obsidian.note.upsert` | L2 | Verbal | Solo MemoryProposal confirmado; atomic write + hash |
| `action.undo` | L2 | Verbal | Solo mutaciones Jarvis; puede borrar creación propia |

\* Por defecto L1. Una task puede marcarse L2 en el registro (ej. reiniciar servicio de dev que tumba estado).
\*\* Default L2, floor L1, nunca L0. Sin manifest → DENY (ADR-0021).

---

## 7. Confirmaciones

### 7.1 Objeto Confirmation

```json
{
  "action_id": "act_01JARVIS8T",
  "tool": "obsidian.note.upsert",
  "risk_level": "L2",
  "summary": "Añadir sección 'Riesgos de autenticación' a Projects/Somnus/Risks.md",
  "impact": "Modifica una nota; se puede deshacer en esta sesión si el hash coincide",
  "challenge": "confirmo nota de riesgos",
  "expires_at": "2026-08-06T18:42:00-06:00",
  "argument_hash": "sha256:...",
  "allowed_once": true
}
```

### 7.2 Reglas

1. El `argument_hash` se calcula sobre argumentos canónicos (JSON ordenado, UTF-8).
2. Cualquier cambio de argumentos invalida la confirmación.
3. TTL por defecto: **visual 60 s**, **voz 30 s** (ADR-0010).
4. `allowed_once`: tras uso o rechazo, el confirmationId muere.
5. Matching del challenge: normalización ligera (trim, lower-case, colapsar espacios). No fuzzy matching agresivo.
6. Si confianza STT < umbral, rechazar y pedir repetición o botón en UI (el botón L2 en UI puede aceptarse como canal alternativo **si muestra el mismo summary**; no es L3).
7. Varias acciones pendientes: solo la destacada en UI es confirmable; otras permanecen en cola o se cancelan por política (preferencia MVP: **una sola** awaiting_confirmation a la vez).

### 7.3 Frases de ejemplo

**Canal visual / challenge tipado (producto):**

- Nota: “Di: **confirmo nota de riesgos**.”
- Cerrar app: “Di: **confirmo cerrar vscode**.”
- Undo: “Di: **confirmo deshacer nota de riesgos**.”

“Sí”, “ok”, “dale”, “proceed” **no** confirman.

**Canal voz diagnóstico (Fase 2, `diagnostics.require_confirmation`):** gramática fija `confirmar` / `cancelar` — ver [VOICE_CONFIRMATIONS.md](VOICE_CONFIRMATIONS.md). Distinta del challenge `confirmo <tool>`.

### 7.4 Canal botón L2 (UI)

Permitido como alternativa a la voz cuando:

- El summary completo está visible, y
- El botón está etiquetado con el verbo+objeto (no un “Confirm” genérico), y
- Se envía el mismo `confirmationId` + `argument_hash`.

Esto no sustituye el botón duro obligatorio de L3.

---

## 8. Controles de sesión (fuera del catálogo de riesgo)

| Control | Siempre | Notas |
|---|---|---|
| `audio.stop` / “detente” / “cancela” | Sí | Prioridad máxima |
| Cancel acción pendiente | Sí | Sin challenge |
| Cancel Cursor run | Sí | Mapea a `cursor.run.cancel` |
| Consultar estado | Sí | Health |

Estos controles **no** pueden ser deshabilitados por política de herramientas.

---

## 9. Allowlists que condicionan lo “automático”

Aunque una tool sea L0/L1, falla cerrada si sale del ámbito:

| Ámbito | Registro |
|---|---|
| Aplicaciones | `executable_id` → path + args policy |
| Carpetas de archivos | roots allowlisted |
| Vault Obsidian | `vault_id` → path |
| Repos | `repo_id` → path + branches |
| Tareas PowerShell | `taskId` enum + plantilla |
| Dominios web (Fase 2) | allowlist Playwright |
| Volumen | `min`/`max` (ej. max 100, default soft-cap 80 para saltos absolutos grandes) |

---

## 10. Interacción con Cursor

```mermaid
sequenceDiagram
    participant U as Usuario
    participant J as JarvisPolicy
    participant C as CursorAgent
    U->>J: Peticion
    J->>C: Prompt + contexto allowlisted
    C-->>J: Texto o plan propuesto
    Note over J: Cursor no ejecuta Windows
    J->>J: Traducir a ToolRequests
    J->>J: Evaluar L0-L4
    alt L2+
      J->>U: Challenge
      U->>J: Confirmacion
    end
    J->>J: Broker ejecuta
```

Permisos ACP de Cursor, si se usan, son **adicionales** y solo gobiernan la sesión Cursor. No autorizan tools de Windows.

---

## 11. Escalada denegada (MVP)

Si el planificador solicita una capacidad no registrada:

1. No se sintetiza una tool ad-hoc.
2. Se responde: capacidad no disponible / prohibida.
3. Se audita `policy.denied` con la intención resumida (sin payload peligroso).

---

## 12. Decisiones y alternativas

| Decisión | Justificación | Descartada |
|---|---|---|
| `app.close_safe` = L2 | Puede destruir trabajo no guardado | Tratarlo como L1 “local reversible” |
| Una sola confirmación pendiente | Reduce ambigüedad de voz | Cola multi-challenge |
| Botón L2 con label contextual | Accesibilidad y STT pobre | Solo voz |
| L3 no expuesto en MVP | Evita dualidad “prohibido pero implementado” | Implementar push con botón ya |

---

## 13. Riesgos y casos límite

| Caso | Comportamiento |
|---|---|
| Usuario dice el challenge de otra acción vieja | Fail; expired/unknown id |
| Challenge correcto tras cambiar args en UI | Fail por hash |
| Dos “sí” seguidos | Ignorar; no hay challenge |
| Undo cuando el archivo cambió fuera de Jarvis | Fail; hash mismatch |
| Task registrada mal clasificada como L1 siendo destructiva | Bug de config; review de allowlist + tests |

---

## 14. Dependencias

- PRODUCT_SPEC (capacidades)
- TOOL_CATALOG (detalle)
- SECURITY_MODEL (amenazas de confirmación)
- ACCEPTANCE_CRITERIA (1000 sims L2/L3)

---

## 15. Preguntas pendientes

1. ¿TTL 60 s es cómodo en uso real bilingüe?
2. ¿El botón L2 debe exigir mantener pulsado 500 ms para evitar misclicks?
3. ¿`task.run_registered` para `restart_dev_server` será L1 o L2 por defecto?

---

## 16. Criterios de aprobación

- [ ] Las cuatro respuestas de cierre de Fase 0 están explícitas (§5).
- [ ] Matriz 15 tools completa.
- [ ] Challenge con hash, TTL, one-shot.
- [ ] Prohibiciones iniciales listadas.
- [ ] Coherencia con TOOL_CATALOG y SECURITY_MODEL.
- [ ] `app.close_safe` documentado como L2.

---

## 16bis. Learned Skills (Fase 11)

Aprender un skill **no** amplia permisos. Cada ejecución de cada step re-evalúa PolicyEngine. Prohibido persistir `skip_confirmation`, `override_policy`, `admin` o `allow_shell` en definiciones aprendidas. Ver [SKILL_SECURITY.md](SKILL_SECURITY.md).

---

## 17. Historial

| Fecha | Cambio |
|---|---|
| 2026-08-06 | Creación inicial Fase 0 |
| 2026-08-08 | Nota F11: skills no congelan ni amplían permisos |
