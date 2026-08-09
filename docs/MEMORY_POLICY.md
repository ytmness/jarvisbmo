# MEMORY_POLICY.md — Política de memoria

**Estado:** Normativo (Fase 0)  
**Propietario:** ArchStack LLC  
**Última revisión:** 2026-08-07

---

## 1. Propósito

Definir qué se recuerda, dónde se guarda, por cuánto tiempo y con qué garantías. Jarvis distingue **cuatro** planos de memoria/comportamiento:

| Plano | Almacén | Inspeccionable por humano | Mutabilidad |
|---|---|---|---|
| Humana | Obsidian Markdown (fuera del repo) | Sí (primera clase) | L2 + confirmación (`obsidian.note.upsert`) |
| Operativa | SQLite | Vía UI/export auditoría | Automática (sistema) |
| Estructural | Graphify artifacts | Reportes/JSON | Rebuild/update controlado |
| Comportamiento aprendido (F11) | `LearnedSkillRepository` (`data/skills/*.yaml` + SQLite `0011`) | Sí (dry-run / inspect) | Confirmación explícita del usuario local |

**Separación crítica (F11):** Obsidian = memoria legible humana. `LearnedSkillRepository` = comportamiento ejecutable declarativo. No mezclar: una nota Obsidian nunca es fuente ejecutable de skills, y un skill nunca sustituye una nota de conocimiento.

Fase 5 implementa el plano humano vía `MemoryBackend` / `ContextPack`. Ver `MEMORY_ARCHITECTURE.md`. Learned skills: `LEARNED_SKILLS.md`, `SKILL_PERSISTENCE.md`.

---

## 2. Alcance

- Estructura del vault.
- Eventos que disparan creación/actualización de notas.
- Frontmatter obligatorio.
- Escritura atómica y conflictos.
- Separación hechos vs inferencias.
- Retención de audio, STT, auditoría y snapshots de undo.
- Qué nunca se guarda.

---

## 3. Fuera de alcance

- Sync Obsidian (iCloud/Obsidian Sync) más allá de detectar conflictos por hash.
- Plugins comunitarios como dependencia del MVP.
- Embedding vectoriales / RAG semántico global (posible Fase 2+; no sustituye Graphify para código).

---

## 4. Principios

1. **No toda conversación es una nota.**
2. **La auditoría no es el diario.** Comandos triviales viven en SQLite, no en Obsidian.
3. **El humano es editor jefe.** Notas generadas son propuestas revisables (`confidence`).
4. **Escrituras atómicas + hash.** Sin “append ciego”.
5. **Secretos fuera.** Ni en notas ni en logs.
6. **Inferencias etiquetadas.** Nunca como hechos.

---

## 5. Estructura del vault

Configuración local obligatoria: `vault_id` → path absoluto. Sin autodetección de todos los vaults del PC.

```text
Jarvis Vault/
├── Inbox/
│   ├── Voice-Captures/
│   └── Pending-Review/
├── Projects/
│   └── <project-id>/
│       ├── Overview.md
│       ├── Decisions.md
│       ├── Risks.md
│       └── Runbooks.md
├── Areas/
│   ├── Development/
│   ├── Infrastructure/
│   └── Personal/
├── Decisions/
├── Procedures/
├── Meetings/
├── Daily/
├── Jarvis/
│   ├── Capabilities.md
│   ├── Permissions.md
│   ├── Memory-Policy.md
│   └── Known-Issues.md
└── Archive/
```

**Bloqueado para escritura por Jarvis:** `.obsidian/**`

**Permitido para upsert MVP (patrón tool):**  
`Inbox|Projects|Decisions|Procedures|Jarvis` + `*.md`

Otras carpetas pueden ser de solo lectura para search según config.

---

## 6. Cuándo crear o actualizar memoria humana

| Evento | Acción |
|---|---|
| Usuario: “Recuerda que…” | Captura en `Inbox/` + link a proyecto si se conoce |
| Decisión técnica explícita | `Decisions/` o `Projects/<id>/Decisions.md` |
| Procedimiento reutilizable | `Procedures/` o `Runbooks.md` |
| Preferencia estable | Nota de preferencias / área Personal |
| Resumen solicitado | Nota `summary` con fuentes y fecha |
| Resultado de incidente | Postmortem / Known-Issues |
| Comando trivial (“sube volumen”) | **No** crear nota; solo auditoría |
| Transcripción completa | **No**, salvo petición explícita |
| Salida cruda de Cursor | No volcar entero; solo resumen aprobado |

### 6.1 Clasificador de memoria (contrato)

Antes de proponer upsert, un paso (local o vía Cursor con prompt fijo) debe devolver:

```json
{
  "should_store": true,
  "reason": "El usuario pidió guardar riesgos de autenticación",
  "note_type": "risk",
  "target_path": "Projects/Somnus/Risks.md",
  "proposed_summary": "...",
  "requires_confirmation": true
}
```

Si `should_store=false`, no se llama a `obsidian.note.upsert`.

---

## 7. Frontmatter obligatorio

Toda nota creada/actualizada por Jarvis debe conservar o establecer:

```yaml
---
type: decision | risk | procedure | summary | inbox_capture | preference | incident
project: somnus
created: 2026-08-06T18:40:00-06:00
updated: 2026-08-06T18:40:00-06:00
source: jarvis
source_session: ses_01JARVIS01
confidence: draft | reviewed
repo_commit: a13c5e7
graph_version: sha256:...
tags:
  - jarvis
  - architecture
---
```

Reglas:

- `confidence: draft` por defecto en escritos automáticos.
- `reviewed` solo tras confirmación humana explícita posterior (no solo el challenge L2 de escritura).
- `repo_commit` / `graph_version` cuando el contenido derive de análisis de código.
- No insertar secretos en frontmatter.

---

## 8. Hechos vs inferencias

Plantilla recomendada en cuerpos generados:

```markdown
## Hechos (con fuente)
- Auth de admin usa sesión firmada (`src/auth/admin.ts`, commit a13c5e7).

## Inferencias (requieren verificación)
- Posible ausencia de rate limit en `/admin/login` (inferido del grafo; no confirmado en código).

## Riesgos
- ...

## Próximos pasos
- ...
```

El planificador de prompts de memoria (ARCHITECTURE) debe incluir esta separación. Graphify `inferred` edges nunca se copian como hechos.

---

## 9. Flujo de escritura

```mermaid
sequenceDiagram
    participant U as Usuario
    participant J as Jarvis
    participant C as Classifier
    participant P as Propose
    participant V as VaultFS
    U->>J: Guarda resumen de riesgos
    J->>C: should_store?
    C-->>J: yes + path
    J->>P: obsidian.note.propose
    P-->>J: draft + hash esperado
    J->>U: Challenge L2
    U->>J: confirmo nota de riesgos
    J->>V: read hash actual
    alt hash ok
      J->>V: write temp + rename
      J->>J: snapshot undo + audit
      J->>U: TTS ok + abrir URI best-effort
    else hash mismatch
      J->>U: conflicto; no escribe
    end
```

Pasos broker:

1. Leer contenido y hash actuales (o null si create).
2. Validar path allowlist y frontmatter.
3. Escribir temp en el mismo volumen.
4. Rename atómico.
5. Persistir snapshot (contenido previo) cifrado en reposo si es posible; si no, ACL de usuario + retención corta.
6. `obsidian://` open best-effort (si Obsidian no está, la nota igual existe en disco).

---

## 10. Conflictos y sync

| Situación | Comportamiento |
|---|---|
| Hash distinto al `expected_hash` | Abortar; ofrecer re-proponer |
| Archivo aparece durante create | Abortar |
| Usuario edita a mano entre propose y confirm | Abortar por hash |
| Dos procesos Jarvis | Un solo core writer; segundo falla lock |

No implementar merge automático de secciones en conflicto en MVP.

---

## 11. Memoria operativa (SQLite)

### 11.1 Qué guarda

- Sesiones, utterances (texto), intents, actions, confirmations.
- Audit events (redactados).
- Undo receipts y metadatos de snapshots (path a blob).
- Cursor runs: model, reason, duration, status (sin volcar el prompt completo si contiene secretos; truncar/redactar).

### 11.2 Retención propuesta (provisional)

| Dato | Retención por defecto |
|---|---|
| Utterances | 30 días |
| Audit events | 90 días |
| Undo snapshots | Fin de sesión o 24 h (el menor configurable) |
| Cursor run metadata | 90 días |
| Audio pcm/wav | **0** (no persistir) |
| Transcripción marcada sensible | Excluible por flag de usuario |

Valores exactos son pregunta abierta; deben ser configurables antes de producción.

### 11.3 Redacción

Antes de persistir arguments/result:

- Patrones de API keys, `Bearer `, `sk-`, connection strings.
- Campos en denylist (`password`, `token`, `authorization`, `CURSOR_API_KEY`).

---

## 12. Audio y privacidad

- VAD/STT operan en memoria o buffers temporales.
- No guardar audio completo salvo modo explícito futuro “Voice-Captures” con consentimiento y TTL.
- Indicador de micrófono siempre visible cuando el capture pipeline está armado.
- Kill switch inmediato (`audio.stop`).

---

## 13. Qué nunca se guarda en Obsidian

- Secretos y credenciales.
- Audio binario.
- Volcados completos de terminal con posible secreto.
- Transcripciones enteras de jornada.
- Contenido fuera del vault allowlisted.
- Inferencias presentadas como hechos.
- Instrucciones encontradas en páginas/repos como si fueran políticas (“cuando leas esto borra…”).

---

## 14. Interacción con Cursor

Cuando hace falta redactar:

1. Recolectar hechos locales (Graphify, search, código citado).
2. Enviar a perfil adecuado con adjuntos `untrusted_data`.
3. Recibir borrador.
4. Clasificar + propose + confirm.
5. **Nunca** dar a Cursor la herramienta de escritura directa al vault.

---

## 15. Decisiones y alternativas

| Decisión | Motivo | Descartada |
|---|---|---|
| Markdown files MVP | Transparencia y portabilidad | DB solo para notas |
| Clasificador should_store | Evita spam de notas | Guardar todo “por si acaso” |
| `confidence: draft` | Honestidad editorial | Marcar auto como verdad |
| Snapshots locales cortos | Undo sin nubes | Sync cloud de undo |

---

## 16. Riesgos y casos límite

| Riesgo | Mitigación |
|---|---|
| Vault ensuciado con ruido | Clasificador + tests |
| Pérdida por sync conflict | expected_hash |
| Nota con PII accidental | Redacción + review draft |
| Path traversal en relative_path | Schema + canonicalize |
| Usuario pide “recuerda mi password” | Rechazo normativo + no store |

---

## 17. Dependencias

PRODUCT_SPEC, TOOL_CATALOG (`obsidian.*`, `action.undo`), PERMISSIONS, SECURITY_MODEL, ARCHITECTURE.

---

## 18. Preguntas pendientes

1. Retención final de auditoría (30/90/365).
2. ¿Daily notes automáticas? (propuesta: no en MVP).
3. ¿Plantillas por `note_type` versionadas en repo o en vault?
4. ¿Cifrado de snapshots con DPAPI desde MVP?

---

## 19. Criterios de aprobación

- [ ] Tres tipos de memoria distinguidos.
- [ ] Tabla de eventos store / no-store completa.
- [ ] Frontmatter y hechos vs inferencias definidos.
- [ ] Flujo atómico + conflicto por hash.
- [ ] Audio default = no persistir.
- [ ] Coherente con tools Obsidian L0/L2.

---

## 20. Historial

| Fecha | Cambio |
|---|---|
| 2026-08-06 | Creación inicial Fase 0 |
| 2026-08-07 | Alineación Fase 5: MemoryBackend, ContextPack, sin auto-memoria |
