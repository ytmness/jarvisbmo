# VOICE_LATENCY.md — Latencia como requisito de producto

**Estado:** Normativo (Fase 10)  
**Código:** `jarvis_audio_contracts.latency.LatencyTrace`

## Métrica primaria

| Nombre | Definición |
|--------|------------|
| `speech_end → first_audio` / `speech_end_to_first_audio_ms` | Fin de utterance del usuario hasta el primer audio TTS audible |

Es un **requisito de producto**, no solo telemetría opcional. El fast path existe para servir esta métrica sin saltarse el broker.

## Spans / marcas

`wake`, `speech_start`, `speech_end`, `transcription_*`, `routing_*`, `ai_start`, `cursor_first_token`, `tts_first_audio`, `tts_complete`, `total_perceived`.

Persistencia: `audio_metrics` vía `LatencyTrace.persist`; evento `voice.latency.recorded` **sin** secretos ni prompts.

## Diagnóstico

```powershell
.\.venv\Scripts\jarvis-diag.exe voice-trace
```

Secciones esperadas: VOICE / ROUTING / TOOLS / LATENCY / MEMORY / VISION / STATE.

## Presupuesto de diseño (orientativo)

| Camino | Expectativa |
|--------|-------------|
| Fast path local | Mínimo RTT (sin Cursor) |
| Cursor + TTS streaming | Primera oración antes del texto completo |
| DORMANT | Sin costo de modelo |

## Depuración

`JARVIS_VOICE_DEBUG=1` puede devolver transcript/reply en HTTP local; **nunca** a SQLite/eventos.

## Referencias

[TTS_STREAMING.md](TTS_STREAMING.md), [FAST_PATH.md](FAST_PATH.md), ADR-0108.
