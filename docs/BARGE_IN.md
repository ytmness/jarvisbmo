# BARGE_IN.md — Interrupción por intención

**Estado:** Normativo (Fase 10)  
**ADRs:** 0093 (base), 0095 (keyword anti-eco), 0107

## Principio

Durante TTS, solo una **intención de interrupción** cancela la voz. Habla genérica o eco del altavoz **no** basta.

`VoiceActivityDetection` (energía + VAD) **solo segmenta** audio candidato.
`InterruptionIntentDetector` (STT local corto + `VoiceStopMatcher`) decide si hay keyword.

## Keywords (ejemplos)

`detente`, `para`, `basta`, `stop`, `cállate`, `silencio`, «deja de hablar» (matcher / `IntentCategory.INTERRUPT`).

## Parámetros anti-eco

| Parámetro | Default / política |
|-----------|-------------------|
| `barge_in_grace_ms` / `barge_in_initial_guard_ms` | 900 |
| `barge_in_min_energy` | 0.085 (0 = desactiva el energy gate) |
| VAD barge-in | `speech_threshold` (=`start_threshold`) + boost (~0.25); `silence_threshold` (=`end_threshold`); `min_speech_ms ≥ 550` |
| `NoiseProfile` | ephemeral; calibra piso antes/durante turno — no se persiste con PCM |

Durante la gracia, no se abre el micrófono de barge-in (evita eco Sabina → mic).

Stop keywords (`detente`, `detenerse`, `basta`, …) y sleep (`puedes dormir`, `dormirse`, …) cancelan TTS. Sleep además lleva la sesión a `DORMANT`.

## AEC (limitación documentada)

Jarvis **no** implementa cancelación de eco acústica (AEC) de hardware/software. La protección es heurística: gracia inicial, umbral de energía, VAD estricto y **solo keyword**. En entornos muy reverberantes el falso barge-in puede subir; calibrar `NoiseProfile` y gracia.

## Half-duplex

- Captura de turno de usuario: half-duplex (no se reinyecta TTS al Whisper principal).
- Barge-in solo en estado `SPEAKING` (conversation / assistant speaking), con canal ligero de mic aparte.

## Cascada al detectar keyword

1. Evento `audio.barge_in.detected` (sin prompts/secretos).
2. Cancelar `TtsQueue` / SpeechPort (`queue.cancel()` drena pendientes).
3. Cancelar run Cursor si aplica (`AiOrchestrator.cancel` → `run.cancel`).
4. No ejecutar tools pendientes no autorizadas.
5. Estado conversacional → `CANCELLED` luego follow-up / listening.

Sueño («puedes dormir» / «dormirse») **también** cancela TTS por el mismo monitor (razón `sleep_keyword`) y luego entra `DORMANT`. Fuera de TTS sigue siendo ruta `SLEEP`.

## Referencias

[CONVERSATION_RUNTIME.md](CONVERSATION_RUNTIME.md), [TTS_STREAMING.md](TTS_STREAMING.md), ADR-0107.
