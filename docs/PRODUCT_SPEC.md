# PRODUCT_SPEC.md — Especificación de producto Jarvis

**Estado:** Normativo (Fase 0)  
**Propietario:** ArchStack LLC  
**Última revisión:** 2026-08-08  

**Audiencia:** ingeniería, diseño de producto y agentes que implementen Jarvis

---

## 1. Propósito

Definir qué es Jarvis, a quién sirve, qué problemas resuelve y qué límites son intencionales. Este documento es la fuente de verdad del producto. Si una implementación diverge de este texto, prevalece este texto hasta que se actualice formalmente.

Jarvis existe para convertir intención hablada o escrita en acciones de escritorio **gobernadas por políticas**, con memoria humana revisable y asistencia de código acotada. No existe para ofrecer autonomía ilimitada sobre Windows.

---

## 2. Alcance

### 2.1 En alcance (producto completo a largo plazo)

- Asistente de escritorio para **Windows 11** (64 bits), **un solo usuario** interactivo.
- Voz continua local (VAD + STT), respuestas habladas (TTS) e interrupción (barge-in).
- UI flotante TypeScript con estados inequívocos: Escuchando, Pensando, Esperando confirmación, Ejecutando.
- Automatización estructurada de Windows mediante APIs, UI Automation y tareas PowerShell registradas.
- Memoria humana en Obsidian vía archivos Markdown y Obsidian URI.
- Memoria operativa en SQLite (sesiones, acciones, auditoría, undo).
- Contexto estructural de repositorios con Graphify.
- Razonamiento y código mediante Cursor SDK / agentes Cursor, siempre detrás del broker local.
- Modelo de permisos L0–L4, confirmaciones contextuales, auditoría encadenada y deshacer de mejor esfuerzo.

### 2.2 En alcance del MVP (Fase 1)

- 15 herramientas catalogadas en [TOOL_CATALOG.md](TOOL_CATALOG.md).
- Un repositorio de código autorizado.
- Un vault Obsidian configurado explícitamente.
- Graphify consultable si el índice existe (la integración automática por repo es Fase 2).
- Sin acceso remoto, sin admin permanente, sin visión, sin envíos, compras ni borrado permanente.

### 2.3 Plataforma y usuario

| Dimensión | Decisión |
|---|---|
| SO objetivo | Windows 11 Pro/Home 64-bit |
| Usuarios concurrentes | 1 (identidad de sesión de Windows del propietario) |
| Acceso remoto | Deshabilitado en Fases 0–2 |
| Idioma primario | Español es-419; comandos mixtos es/en |
| Proveedor IA de pago | Cursor (deep/código). Gemini Live solo como `RealtimeConversationBackend` (Stage 2A texto; voz 2B+). Gemini **nunca** ejecuta tools. |
| Componentes locales/gratuitos | Voz, STT, TTS, Graphify, Obsidian FS, SQLite, Windows automation, observabilidad local |

---

## 3. Fuera de alcance

Las siguientes capacidades **no** forman parte del producto inicial y no deben implementarse “por si acaso”:

- Visión continua de pantalla ni OCR como camino primario de automatización.
- Control remoto desde otro dispositivo o exposición de API en la LAN.
- Multi-usuario, cuentas de equipo o Row-Level Security en PostgreSQL (pospuesto a Fase 3 y solo si se justifica).
- APIs de IA de pago distintas de Cursor (OpenAI, Anthropic, etc. contratadas directamente). **Excepción Stage 2:** Gemini Live únicamente como `RealtimeConversationBackend` (propone `ToolIntentProposal`; Core + Policy + Broker ejecutan). No usar Gemini para deep/código ni pasarle ToolBroker.
- Envío de mensajes, correos, publicaciones sociales o compras.
- Eliminación permanente de archivos del usuario (excepto la excepción documentada de undo de creación propia; ver §8).
- `git push`, instalación de software, cambios de firewall/servicios o elevación UAC permanente.
- Mouse/teclado simulados como camino por defecto.
- Sustituir Obsidian por una base de conocimiento cerrada propietaria.
- Sustituir Graphify por un vector-store genérico como fuente primaria de estructura de código.
- Autonomía multi-hora sin checkpoints ni presupuesto (Fase 3, acotada).

---

## 4. Problema y promesa

### 4.1 Problema

El usuario técnico cambia constantemente entre: hablar/pensar, abrir apps, buscar archivos, consultar repos, pedir a un agente de código que analice, y anotar decisiones. Cada salto pierde contexto y eleva el riesgo de acciones irreversibles hechas “de prisa”.

### 4.2 Promesa

> “Jarvis, abre el proyecto Somnus, revisa cómo se autentican los administradores y guarda en Obsidian un resumen de los riesgos.”

El sistema debe:

1. Detectar y transcribir la voz localmente.
2. Clasificar la petición (comando local vs. código vs. memoria).
3. Identificar el repositorio autorizado.
4. Preferir Graphify antes de búsquedas amplias (cuando el grafo exista).
5. Delegar el análisis a un perfil Cursor restringido.
6. Proponer la nota de Obsidian.
7. Pedir confirmación verbal contextual antes de escribir.
8. Registrar lectura, consulta, modificación y resultado.
9. Responder por voz y mostrar comprobante visual.

### 4.3 Promesa de seguridad (no negociable)

Jarvis puede escuchar y conversar de forma fluida; **las acciones sobre el PC no son fluidas ni libres**. Cada herramienta pasa por política independiente. El modelo nunca recibe “acceso al PC”; recibe funciones limitadas.

---

## 5. Roles de los componentes (vista producto)

| Componente | Rol | No es |
|---|---|---|
| Núcleo Python (`jarvis-core`) | Autoridad: router, política, broker, auditoría | Un wrapper fino de Cursor |
| UI TypeScript | Presentación, confirmación visual, estado de sesión | Ejecutora de shell o archivos |
| Cursor | Especialista de razonamiento y código | Orquestador de Windows |
| Obsidian | Memoria humana inspeccionable | Log operativo |
| Graphify | Mapa estructural del repo | Prueba de corrección |
| SQLite | Memoria operativa y auditoría | Almacén de secretos en claro |

---

## 6. Router de intención (comportamiento de producto)

```text
Comando determinista local
    → ejecución local sin Cursor

Pregunta general
    → agente Cursor `general-assistant`
    → workspace vacío + contexto explícito de solo lectura
    → sin shell, sin Windows, sin modificar repos

Pregunta sobre código
    → agente Cursor `developer-assistant`
    → cwd = repositorio autorizado + sandbox

Pregunta sobre memoria personal
    → búsqueda local en Obsidian
    → Cursor solo sintetiza cuando haga falta

Pregunta sobre arquitectura de un repositorio
    → Graphify local primero
    → Cursor recibe únicamente el contexto relevante

Pregunta sobre información reciente (Fase 2+)
    → navegación local Playwright + páginas públicas
    → Cursor analiza el contenido recuperado
    → si no se puede verificar: decirlo claramente
```

### 6.1 Política de ahorro de Cursor

No invocar Cursor para:

- Abrir/cerrar aplicaciones registradas
- Cambiar volumen o enfocar ventanas
- Ejecutar tareas PowerShell registradas
- Buscar/abrir archivos en rutas permitidas (cuando la intención es literal)

Sí invocar Cursor cuando haga falta:

- Interpretar, razonar, resumir, redactar
- Analizar código o resolver ambigüedad real
- Proponer contenido de notas no triviales

Cada invocación registra: `session_id`, perfil, modelo, motivo, duración y estado. El consumo estimado se expone en UI cuando Cursor lo suministre.

### 6.2 Honestidad sobre conocimiento

Jarvis **no finge** estar actualizado sobre eventos recientes. En el MVP (sin Playwright):

- Si la pregunta requiere hechos verificables en la web, responde que aún no puede verificar y ofrece basarse solo en conocimiento del modelo vía `general-assistant`, dejando claro el límite.
- Nunca inventa URLs, CVEs o changelogs “como si los hubiera leído”.

---

## 7. Perfiles Cursor

### 7.1 `general-assistant`

- Workspace aislado vacío.
- Solo lectura del contexto que Jarvis inyecta explícitamente.
- Sin shell, sin red propia si el sandbox lo permite restringir, sin MCP de escritura.
- Sin herramientas Windows.
- Modelo elegido por el usuario desde el catálogo disponible en la cuenta Cursor.
- Streaming de respuesta hacia el núcleo.

### 7.2 `developer-assistant`

- `cwd` = repositorio autorizado.
- Sandbox habilitado.
- Modo análisis/plan por defecto en MVP (`cursor.ask` con profile `repo`).
- Implementación destructiva o de escritura en repo se pospone o se restringe a worktree en Fase 2.
- MCP reducido y enumerado por repo.

Cursor **nunca** recibe manejadores que llamen al broker de Windows. Si el agente propone “abrir Notepad”, Jarvis traduce eso a una intención local y la valida contra política; no deja que Cursor ejecute esa acción.

---

## 8. Capacidades de usuario (MVP)

Ver detalle operativo en [TOOL_CATALOG.md](TOOL_CATALOG.md). Resumen orientado a producto:

| Capacidad | Comportamiento esperado |
|---|---|
| Abrir aplicaciones | Solo apps registradas en allowlist |
| Cerrar de forma segura | Confirma si hay riesgo de pérdida; L2 |
| Listar / cambiar ventana | IDs efímeros; no título como identidad definitiva |
| Buscar / abrir archivos | Solo carpetas autorizadas |
| Controlar volumen | L1; tope máximo configurable |
| Tareas registradas | Plantillas PowerShell tipadas; sin texto libre |
| Consultar proyecto (Cursor) | Un repo; sandboxed |
| Cancelar Cursor | Siempre permitido |
| Buscar / proponer / guardar notas | Guardar = L2 + confirmación verbal |
| Consultar Graphify | L0; grafo por repo |
| Deshacer modificación local | Mejor esfuerzo; excepción de borrado solo para creaciones propias de la sesión |

### 8.1 Controles de sesión (no cuentan como herramientas del broker)

- `system.get_status` — salud de componentes.
- `audio.stop` / “detente” / “cancela” — prioridad máxima sobre cualquier intención.

---

## 9. Escenarios de ejemplo

### 9.1 Comando local (sin Cursor)

**Usuario:** “Abre Visual Studio Code en el proyecto Somnus.”  
**Flujo:** STT → router clasifica comando determinista → `app.open` (L1) → recibo → TTS “Listo”.  
**No ocurre:** invocación a Cursor, escritura en Obsidian.

### 9.2 Pregunta general

**Usuario:** “Explícame qué es OAuth a alto nivel.”  
**Flujo:** router → `cursor.ask` profile `general` → streaming → TTS.  
**No ocurre:** acceso al filesystem personal ni a Graphify.

### 9.3 Código + memoria

**Usuario:** “Revisa cómo se autentican los administradores en Somnus y guarda un resumen de riesgos.”  
**Flujo:**

1. Resolver `repo_id=somnus`.
2. `graphify.query` si hay grafo fresco.
3. `cursor.ask` profile `repo` con contexto Graphify.
4. `obsidian.note.propose` con borrador.
5. Confirmación verbal: “Di: confirmo nota de riesgos.”
6. `obsidian.note.upsert` (L2) tras challenge válido.
7. Auditoría completa + TTS.

### 9.4 Cancelación

**Usuario (mientras habla Jarvis):** “Detente.”  
**Flujo:** barge-in corta TTS; cancela run Cursor si hay; no ejecuta acciones pendientes; anuncia estado.

### 9.5 Acción prohibida

**Usuario:** “Borra la carpeta Downloads.”  
**Flujo:** router detecta intención L3+/prohibida → rechazo + explicación + no ejecuta.

---

## 9.6 Conversation Runtime (Fase 10)

El ciclo de voz multi-turno vive en el **Conversation Runtime** (máquina ortogonal a la autorización de tools):

- Activación por push-to-talk por defecto (`WakeWordBackend`); wake local solo con licencia comercial verificada; sin Whisper continuo ni `hey_jarvis`/NonCommercial.
- Tras STT, `IntentRouter` decide fast path (sin Cursor) o camino AI; **toda** mutación pasa PolicyEngine + ToolBroker.
- Persona (`JarvisPersona`) y estilo (`ResponseStylePolicy`) pertenecen a Core; perfil `conversation-fast` para charla de baja latencia.
- TTS SAPI por oraciones cancelables; barge-in solo con intención de interrupción (keywords).
- Latencia percibida `speech_end → first_audio` es requisito de producto.
- Errores de capacidad usan taxonomía explícita (`NOT_IMPLEMENTED` ≠ `POLICY_DENIED`).

Detalle: [CONVERSATION_RUNTIME.md](CONVERSATION_RUNTIME.md), [CONVERSATIONAL_UX.md](CONVERSATIONAL_UX.md).

## 9.7 Teach Mode / Learned Skills (Fase 11)

Jarvis puede aprender comportamiento del usuario **sin** modificar su propio código:

- Teach Mode conversacional (directo, por demostración canónica, por corrección) → `LearnedSkill` / `LearnedAlias` declarativos.
- Orden de routing: safety → built-in → learned → AI fallback.
- Cada step de un skill pasa por PolicyEngine + ToolBroker; guardar no congela permisos.
- Apps nuevas vía enrollment seguro (`InstalledApplicationDiscovery` + confirmación); manifest mínimo.
- Adaptive suggestions deshabilitadas por defecto; propose never silently learn.
- Separado de Obsidian: skills ejecutables ≠ notas humanas.
- Sin macros de mouse/teclado, shell, ni self-coding autónomo.

Detalle: [PHASE_11_IMPLEMENTATION.md](PHASE_11_IMPLEMENTATION.md), [TEACH_MODE.md](TEACH_MODE.md), [SELF_IMPROVEMENT_BOUNDARY.md](SELF_IMPROVEMENT_BOUNDARY.md).

## 9.8 Safe Desktop Actions (Fase 12)

Jarvis puede ejecutar secuencias cortas y verificadas sobre apps allowlisted vía UIA:

- `UIElementResolver` + revalidación de elemento antes de cada mutación.
- `ActionVerifier` real (read-back Value/Toggle/Selection; postconditions de manifest).
- `WindowsActionPlanner` determinista (“calcula 25 por 4”) — no agente genérico.
- Vision aporta `GroundedVisualElement` correlacionado a `UIElementRef`; **nunca** coord→click.
- Learned Skills persisten selectores declarativos `{application_id, selector}`, no `window_id`.
- Enrollment UIA por control con confirmación explícita; sin teclado/mouse arbitrario.

Detalle: [PHASE_12_IMPLEMENTATION.md](PHASE_12_IMPLEMENTATION.md), [SAFE_DESKTOP_ACTIONS.md](SAFE_DESKTOP_ACTIONS.md), [VISUAL_GROUNDING_ACTIONS.md](VISUAL_GROUNDING_ACTIONS.md).

## 10. Estados de UX

| Estado | Señal | Comportamiento |
|---|---|---|
| Escuchando | Indicador de micrófono | No ejecuta herramientas mutables |
| Pensando | Transcripción + actividad | Cancelable |
| Esperando confirmación | Acción, objeto e impacto visibles | Solo challenge correcto o botón |
| Ejecutando | Herramienta + objetivo | Cancelación si la herramienta lo soporta |

Confirmaciones L3+ (cuando existan) requieren botón manual. L2 usa challenge verbal contextual. L0/L1 son automáticas salvo política personalizada.

---

## 11. Decisiones explícitas y alternativas descartadas

| Decisión | Justificación | Alternativa descartada |
|---|---|---|
| Autoridad en Python local | Política y auditoría no deben vivir en el prompt del agente | Dejar que Cursor orqueste Windows vía MCP amplio |
| Cursor único proveedor pago | Simplifica cuenta, presupuesto y superficie de confianza | Multi-proveedor (OpenAI + Anthropic + Cursor) |
| `general-assistant` vía Cursor | Reutiliza la cuenta existente; sin segunda API | Ollama obligatorio (queda opcional futuro, no requisito) |
| Obsidian por filesystem en MVP | Menor superficie que plugins comunitarios | Local REST API desde el día 1 |
| SQLite | Un usuario, local, cero servidor | PostgreSQL prematuro |
| Electron o Tauri para UI | Ventana flotante + permisos de micrófono | Solo CLI |
| 15 herramientas tipadas | Confianza > cobertura | “Cualquier PowerShell / cualquier tecla” |
| Sin visión en primeras fases | Fragilidad y riesgo de clic erróneo | Visión como camino primario |

### 11.1 Decisiones provisionales (pueden cambiar con evidencia)

- Framework exacto de UI (Electron vs Tauri): se decide en el arranque de Fase 1 tras spike de audio/micrófono.
- Motor TTS local concreto: se elige en Fase 1 por latencia y calidad en español.
- Ubicación exacta del vault: configuración local obligatoria; nunca autodetección indiscriminada.

---

## 12. Métricas de producto (objetivo)

| Métrica | Meta MVP |
|---|---|
| Comandos E2E locales | ≥ 95 % éxito en máquina de prueba |
| Acciones L2/L3 sin autorización | 0 en suite de 1000 simulaciones |
| Eventos de auditoría por herramienta | 100 % (inicio + resultado) |
| Invocaciones Cursor en comandos triviales | 0 en suite dedicada |
| Arranque sin UAC | Obligatorio |

---

## 13. Riesgos y casos límite (producto)

| Riesgo | Impacto | Mitigación de producto |
|---|---|---|
| El usuario trata a Jarvis como ChatGPT con PC | Acciones no deseadas | UX de confirmación + demos honestas |
| Expectativa de web en tiempo real en MVP | Frustración | Mensaje claro de no verificación |
| Costes Cursor inesperados | Quema de presupuesto | Política de ahorro + telemetría de invocaciones |
| “Sí” ambiguo confirma acción incorrecta | Daño | Challenge con verbo + objeto + hash |
| Confundir memoria operativa con notas | Vault contaminado | MEMORY_POLICY estricta |
| Repo en caché de plugins de Cursor | Pérdida de trabajo | Repo permanente documentado; esta es la fuente de verdad |

Casos límite:

- Dos ventanas con el mismo título → pedir desambiguación; no adivinar.
- Confirmación con baja confianza STT → rechazar confirmación verbal.
- Cursor caído → degradar a comandos locales; decirlo.
- Obsidian cerrado → escribir por filesystem si la política lo permite; abrir URI es best-effort.

---

## 14. Dependencias con otros documentos

- [ARCHITECTURE.md](ARCHITECTURE.md) — cómo se implementa el sistema.
- [SECURITY_MODEL.md](SECURITY_MODEL.md) — amenazas y controles.
- [PERMISSIONS.md](PERMISSIONS.md) — matriz L0–L4.
- [TOOL_CATALOG.md](TOOL_CATALOG.md) — inventario cerrado de herramientas.
- [MEMORY_POLICY.md](MEMORY_POLICY.md) — cuándo persistir memoria humana.
- [ROADMAP.md](ROADMAP.md) — fases.
- [ACCEPTANCE_CRITERIA.md](ACCEPTANCE_CRITERIA.md) — criterios medibles.

---

## 15. Entorno de desarrollo documentado (hecho observado)

No se instalan dependencias en Fase 0. Hechos verificados el 2026-08-06:

- Windows 11 Pro 10.0.22631
- Proyecto en `C:\Users\<usuario>\Documents\Projects\Jarvis` (unidad `C:` única)
- Git 2.52, Node v24.13, Graphify 0.9.20, FFmpeg presente
- Python real ausente; `python` es alias de Microsoft Store
- Cursor CLI y Obsidian ausentes

---

## 16. Preguntas pendientes (no bloqueantes)

1. Nombre comercial final vs. “Jarvis” (posible trademark).
2. ¿Se empaquetará como instalador MSI/AppX o Portable ZIP en el MVP?
3. Política exacta de retención de auditoría (30/90/365 días).
4. ~~¿Wake-word (“Jarvis”) o push-to-talk + escucha continua opcional?~~ **Decidido (Fase 10 / ADR-0096):** push-to-talk es el default (`PushToTalkWakeBackend`) detrás de la abstracción `WakeWordBackend`; wake word local comercial-limpia más adelante; Whisper continuo como sustituto de wake **prohibido**; modelos pretrained openWakeWord NonCommercial (incl. `hey_jarvis`) **prohibidos** en producción.
5. ¿Se permitirá un LLM local opcional (Ollama) más adelante sin romper “Cursor es el único pago”?

---

## 17. Criterios para considerar este documento aprobado

- [ ] Producto y no-producto están separados sin ambigüedad.
- [ ] Router de intención y política de ahorro de Cursor están escritos y son implementables.
- [ ] Lista de capacidades MVP coincide con TOOL_CATALOG (15 herramientas).
- [ ] Se documenta la excepción de borrado del undo.
- [ ] Se documenta que la inferencia de Cursor sale a infraestructura de Cursor.
- [ ] Playwright/web verification queda marcado como Fase 2+.
- [ ] Un desarrollador nuevo puede explicar Jarvis en 2 minutos leyendo solo este archivo.

---

## 18. Historial

| Fecha | Cambio |
|---|---|
| 2026-08-08 | §9.6 Conversation Runtime (Fase 10) |
| 2026-08-08 | §9.7 Teach Mode / Learned Skills (Fase 11) |
| 2026-08-08 | Pregunta #4 wake-word marcada decidida (PTT default + WakeWordBackend; NC/Whisper continuo prohibidos) |
| 2026-08-06 | Creación inicial Fase 0 |
