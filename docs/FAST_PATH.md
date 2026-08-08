# FAST_PATH.md — Camino determinista sin Cursor

**Estado:** Normativo (Fase 10)  
**Invariant:** Fast path **omite Cursor**, **nunca** omite PolicyEngine ni ToolBroker.

## Flujo

```text
speech → Whisper → IntentRouter (route=fast_path)
  → ToolRequest tipado (tool_id + arguments)
  → PolicyEngine.evaluate
  → ToolBroker.submit / execute
  → ToolReceipt
  → ResponseStylePolicy (TERSE ack)
  → SpeechFormatter → TtsQueue → SAPI
```

Sin round-trip al adaptador Cursor cuando `needs_ai=false` y el intent es inequívoco.

## Tools típicas en fast path

| Intent | tool_id | Notas |
|--------|---------|--------|
| Abrir app | `app.open` | Alias → `executable_id` |
| Cerrar app | `app.close_safe` | L2 verbal cuando aplique |
| Enfocar | `window.focus` | title_contains / alias |
| Volumen | `audio.volume.set` / `.get` | nivel 0–100 |
| Ventana | `window.active` / `window.list` | factual |
| Memoria lectura | `obsidian.search` | query acotada |

Herramientas diferidas (`file.search`, `file.open`, `task.run_registered`) **no** se “inventan” en fast path.

## Autorización

Misma matriz L0–L4 y manifests que cualquier otra invocación. Un intent bien parseado no eleva privilegios.

## Fallos esperados

| Fallo | Respuesta hablada |
|-------|-------------------|
| Policy deny | Causa concreta (`POLICY_DENIED`) |
| App no registrada | `APP_NOT_REGISTERED` |
| Confirmación L2+ | Challenge contextual |
| Ambiguous app | No forzar fast path → Cursor / clarify |

## Métricas

`LatencyTrace.route = fast_path`; spans `routing_*` sin `cursor_first_token` (o nulo).

## Referencias

[INTENT_ROUTER.md](INTENT_ROUTER.md), [PERMISSIONS.md](PERMISSIONS.md), ADR-0100.
