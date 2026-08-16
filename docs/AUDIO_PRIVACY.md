# Privacidad de audio

## Prohibido por defecto

- Guardar PCM / WAV / MP3 de captura en SQLite o logs
- Guardar transcripción completa o texto TTS en auditoría
- Enviar audio a servicios de nube
- Descargar modelos en el arranque del daemon

## Excepción Stage 2B/2C (opt-in)

Con `JARVIS_CONVERSATION_BACKEND=gemini_live`:

- Harness `/v1/diagnostics/live-audio` (2B) y runtime `/v1/conversation/live` (2C) pueden enviar PCM a Gemini Live.
- No es el path CURRENT/Phase 10.
- API local en `127.0.0.1`
- Cero persistencia de PCM / WAV / transcript completo en SQLite, logs o auditoría
- `GET .../status` no devuelve PCM ni transcript
- Sin opt-in `gemini_live`, no hay egress de audio a Google
- Playback usa buffer RAM acotado (`FakeRealtimePcmPlaybackSink` / `SoundDevicePcmPlaybackSink`); `InMemoryPcmSink` solo harness 2B

## Permitido

- Metadatos: duración, overflows, RTF, device signature, model name, voice id, session_id, bytes in/out, TTFB, interrupt_count, tool_count, error_code
- Eventos efímeros por WebSocket en loopback
- Corpus de evaluación local acotado en `data/audio-eval/` (gitignored)
- Reconstrucción en RAM (`InMemoryPcmSink`) durante el harness 2B

## Redacción

`sanitize_for_audit` elimina claves `text`, `transcript`, `pcm`, `audio`, `samples`, `reply`, `message`, `prompt`, `content` aunque un evento esté en la allowlist.
