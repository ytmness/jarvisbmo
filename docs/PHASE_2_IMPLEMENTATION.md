# Fase 2 — Implementación (voz local)

## Alcance

Jarvis gana captura push-to-talk, VAD Silero ONNX, transcripción faster-whisper local, TTS SAPI (preferencia es-MX / Sabina), integración half-duplex con la máquina de estados, confirmación verbal diagnóstica y persistencia por allowlist.

Fuera de alcance: wake word, hotkey global, Cursor SDK real, Windows automation, Obsidian, visión, APIs de IA de pago.

## Paquetes nuevos

| Paquete | Rol |
|---------|-----|
| `packages/audio-contracts` | Contratos Pydantic + fixtures + JSON Schema |
| `services/audio-engine` (`jarvis_audio`) | Ports, ring buffer, pipeline, fakes, model manager, voice confirm |
| `integrations/audio` (`jarvis_audio_backends`) | Deps opcionales: sounddevice, silero, faster-whisper, pywin32 |

## Configuración

- `JARVIS_ENV`: `development` \| `test` \| `production`
- En `production`, `diagnostics.*` **no** se registran; `system.get_status` y `audio.stop` sí.
- `JARVIS_WHISPER_MODEL` (default documentado: `small` tras benchmark local)
- `JARVIS_AUDIO_MODE=fake` fuerza backends deterministas

## Pipeline de estados

`IDLE → LISTENING → TRANSCRIBING → THINKING → SPEAKING → IDLE`

Confirmación: `WAITING_CONFIRMATION → LISTENING → … → THINKING → WAITING_CONFIRMATION` y luego aceptación programática.

Half-duplex: mientras TTS habla, los frames de micrófono no alimentan el pipeline.

## Persistencia

ADR-0009: el bus ya no persiste todos los eventos. Solo `AUDIT_EVENT_ALLOWLIST` llega a SQLite; nunca PCM, WAV ni texto de transcripción/TTS.

Migración `0002_audio_metadata.sql`: tablas de metadatos (`audio_config`, `audio_devices_selected`, `audio_models`, `audio_benchmarks`, `audio_metrics`).

## Modelos

Instalación solo con acción explícita (`scripts/whisper_models.py` o API `/v1/audio/models/install`). El daemon nunca descarga en el arranque (`MODEL_MISSING` si falta).

## Benchmark (esta máquina)

Ver `docs/LOCAL_MODELS.md`. Selección activa: **small**.

## Pruebas

`pytest` (64+ passed con `-m "not hardware"`). Suite `tests/hardware` marcada y excluida por defecto.
