# INTENT_ROUTER.md — Clasificación previa al LLM

**Estado:** Normativo (Fase 10)  
**Código:** `jarvis_core.ai.intent_router.IntentRouter`

## Propósito

Clasificar el transcript **antes** de invocar Cursor. Reduce latencia y gasto en comandos inequívocos; no autoriza acciones por sí mismo.

## IntentCategory

| Categoría | Uso típico |
|-----------|------------|
| `LOCAL_CONTROL` | Apps, ventanas, volumen |
| `MEMORY` | Obsidian search / write intent |
| `WEB` | Búsqueda / hechos web → Browser Plane vía AI |
| `VISION` | Inspección visual → `vision.inspect` (UIA-first fast path; imagen/AI solo si UIA no basta y policy lo permite) |
| `DEVELOPER` | Código / Graphify / patches |
| `CONVERSATION` | Charla general |
| `SYSTEM` | Meta / sistema |
| `SLEEP` | Apagar conversación |
| `INTERRUPT` | Parar TTS |
| `UNKNOWN` | Vacío / ambiguo → AI |

## IntentDecision (campos)

`intent`, `confidence`, `route` (`fast_path` \| `cursor` \| `sleep` \| `stop` \| `conversation`), `tool_id`, `arguments` / `parsed_arguments`, `needs_ai`, `ambiguity`, `reason_code`, `speak`, `style_class`.

Umbral orientativo: `confidence_threshold = 0.85` para caminos deterministas fuertes.

## Orden de reglas (resumen)

1. Vacío → `cursor` + ambiguity  
2. Stop keywords → `INTERRUPT` / `stop`  
3. Sleep phrases → `SLEEP`  
4. Volumen / ventana activa / lista → `fast_path`  
5. Abrir/cerrar/enfocar app con alias resuelto → `fast_path`  
6. Memoria lectura con query → `obsidian.search` fast path; escritura → `cursor`  
7. Visión (Cursor/archivos/ventana) → `vision.inspect` fast path (`release_to_ai=false`)  
8. Developer / web → `cursor` (+ `needs_ai`)  
9. Resto conversacional → `cursor`

Aliases locales mínimos: calculator, notepad, explorer, cursor (+ español).

## Qué no hace

- No ejecuta tools
- No altera allowlists
- No inventa tools fuera del catálogo
- No sustituye PolicyEngine

## Salida hacia runtime

```text
route=fast_path → ToolRequest tipado → Policy → Broker
route=cursor    → ModelRouter → AiOrchestrator
route=sleep|stop → handlers locales
```

## Referencias

[FAST_PATH.md](FAST_PATH.md), [RESPONSE_STYLE_POLICY.md](RESPONSE_STYLE_POLICY.md), ADR-0099.
