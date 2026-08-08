# TTS_STREAMING.md — Streaming por oraciones (SAPI)

**Estado:** Normativo (Fase 10)  
**Código:** `SpeechResponsePipeline` (`SentenceSegmenter` + `TtsQueue` + `PlaybackController`), `SpeechPort` SAPI

## Objetivo

Reducir latencia percibida (`speech_end → first_audio`) hablando la **primera oración estable** sin esperar el texto completo del modelo, manteniendo cancelación limpia.

## Componentes

| Pieza | Rol |
|-------|-----|
| `SentenceSegmenter` / `SpeechFormatter` | Parte texto speakable; min/max chunk ~12–280 chars |
| Stream feed | Emite solo oraciones **completas** nuevas del buffer acumulado |
| `TtsQueue` + `PlaybackController` | **Único** camino de reproducción (también con `barge_in=True`) |
| Monitor keyword | Corre en paralelo a toda la cola; cancela en cascada |
| SAPI `SpeechPort` | Backend de producción provisional (Sabina u otras voces Windows) |

## Unificación barge-in

Con `barge_in=True` (default de producción) multi-chunk **también** usa `TtsQueue`. El monitor de interrupción (`InterruptionIntentDetector`) no se limita al primer chunk.

`JARVIS_TTS_STREAM=1` encola deltas de Cursor en la misma `TtsQueue` (no habla word-by-word ni bypasa la cola).

## Licencia

- SAPI: backend actual.
- Piper / `piper1-gpl` (GPL-3.0): **no** dependencia de producto (ADR-0097).
- Futuro TTS neuronal: motor **y** voz con licencias permisivas verificadas.

## Cancelación

Barge-in keyword o `audio.stop` → `TtsQueue.cancel()` + `speech.stop()` + cancel de generación Cursor cuando aplica. Cola drenada; no se lee el resto.

## Speakable text

Markdown/tablas/URLs se limpian (`for_speech` / formatter) antes de encolar. `tts_max_chars=0` = sin truncar respuesta hablada por defecto (ADR-0093/0094).

## Métricas

Marcas `first_tts_chunk_ready`, `tts_first_audio`, `tts_complete`; span primario `speech_end_to_first_audio_ms` vía `LatencyTrace` → `audio_metrics`.

## Referencias

[BARGE_IN.md](BARGE_IN.md), [VOICE_LATENCY.md](VOICE_LATENCY.md), ADR-0097, ADR-0106.
