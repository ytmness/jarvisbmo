# CONVERSATIONAL_UX_TESTING.md — Guion de prueba integrada (Fase 10)

**Estado:** Normativo (Fase 10)  
**Propietario:** ArchStack LLC  
**Última revisión:** 2026-08-08

---

## 1. Propósito

Guion E2E de experiencia conversacional integrada: wake → acción → memoria → web → visión → interrupción → sleep. Complementa suites unitarias; no sustituye markers de seguridad.

---

## 2. Preparación

1. Core en loopback (`scripts/dev.ps1` o equivalente).
2. Arranque integrado:

```powershell
.\scripts\run-integrated.ps1
```

Esperado: modos efectivos `windows=real`, `vision=auto`, `browser=playwright` (o degradación documentada a fake si falta Chromium), `graph=graphify`, `memory=markdown`, `cursor=real`. Revisar el resumen de modos al arrancar.

3. Sesión de diagnóstico:

```powershell
.\.venv\Scripts\jarvis-diag.exe session-new
.\.venv\Scripts\jarvis-diag.exe capability-matrix
```

Confirmar que `NOT_IMPLEMENTED` y `POLICY_DENIED` se distinguen (p. ej. tools diferidas vs. denegación de política).

4. Opcional — baseline de traza:

```powershell
.\.venv\Scripts\jarvis-diag.exe voice-trace
```

---

## 3. Guion integrado (voz)

Usar wake (cuando exista modelo limpio) o push-to-talk por defecto:

```powershell
.\.venv\Scripts\jarvis-diag.exe audio-ptt
```

| # | Acción del usuario | Resultado esperado |
|---|---|---|
| 1 | Activar (wake o PTT) | Transición a `AWAKE` / señal breve; sin pipeline Cursor en `DORMANT` |
| 2 | Iniciar conversación (saludo o petición) | `CONVERSATION_ACTIVE`; turnos siguientes sin re-wake |
| 3 | «Abre Calculator» | Fast path / propose → `app.open`; Calculator visible; ack TERSE |
| 4 | «Pon el volumen al 35 por ciento» | `audio.volume.set` nivel 35; confirmación hablada |
| 5 | «¿Cuál es la ventana activa?» | `window.active` (o equivalente); respuesta con título/proceso |
| 6 | Búsqueda web vía Playwright (p. ej. hecho verificable) | Browser Plane; extracto en contexto; sin auth |
| 7 | Pedir escritura de memoria en Obsidian | `obsidian.note.propose` / `upsert` con confirmación L2 si aplica |
| 8 | Pregunta de visión sobre la ventana activa | `vision.inspect`; si capability del modelo es `UNKNOWN`, Jarvis explica el gate (sin release a AI / sin inventar soporte) |
| 9 | Durante TTS: «para» / «detente» | Keyword barge-in; cola TTS cancelada; no basta eco del altavoz |
| 10 | «Puedes dormir» / «eso es todo» | `VoiceSleepMatcher` → `DORMANT` |

Tras el guion:

```powershell
.\.venv\Scripts\jarvis-diag.exe voice-trace
```

Revisar secciones **VOICE / ROUTING / TOOLS / LATENCY / MEMORY / VISION / STATE**. Verificar que `speech_end_to_first_audio` (o span equivalente) aparece en LATENCY. Sin secretos ni prompts completos en la salida.

---

## 4. Comandos `jarvis-diag` de esta fase

| Comando | Uso |
|---|---|
| `session-new` | Crea sesión de diagnóstico antes del guion |
| `capability-matrix` | Matriz CapabilityStatus (`SUPPORTED`, `NOT_IMPLEMENTED`, `POLICY_DENIED`, …) |
| `voice-trace` | Traza UX post-turno (latencia, routing, tools, estado) |
| `audio-ptt` | Un turno push-to-talk (o entrada al bucle según implementación) |

Script de modos reales:

```powershell
.\scripts\run-integrated.ps1
```

---

## 5. Criterios de paso del guion

- Calculadora abierta y volumen ~35 % verificables en el SO.
- Ventana activa reportada de forma creíble.
- Búsqueda web no inventa hechos sin extracto; falla honesta si browser degradado.
- Memoria: propuesta/upsert auditable; no auto-escritura silenciosa.
- Visión: respeta gate `UNKNOWN` / `VERIFIED_*` sin heurística de nombre de modelo.
- Interrupción solo por palabra clave; sleep deja `DORMANT`.
- `capability-matrix` no mezcla `NOT_IMPLEMENTED` con `POLICY_DENIED`.

---

## 6. Referencias

- [CONVERSATIONAL_UX.md](CONVERSATIONAL_UX.md)
- [AUDIO_TESTING.md](AUDIO_TESTING.md)
- [LOCAL_DEVELOPMENT.md](LOCAL_DEVELOPMENT.md)
- [ACCEPTANCE_CRITERIA.md](ACCEPTANCE_CRITERIA.md) §8g
