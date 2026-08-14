# Privacidad de audio

## Prohibido por defecto

- Guardar PCM / WAV / MP3 de captura en SQLite o logs
- Guardar transcripción completa o texto TTS en auditoría
- Enviar audio a servicios de nube
- Descargar modelos en el arranque del daemon

## Excepción Stage 2B (opt-in)

Con `JARVIS_CONVERSATION_BACKEND=gemini_live`, el harness `/v1/diagnostics/live-audio` puede enviar PCM a la API de Gemini Live. No es el path de voz de producto (Phase 10). Condiciones:

- API local sigue en `127.0.0.1`
- Cero persistencia de PCM / WAV en SQLite, logs o auditoría
- `GET .../status` no devuelve PCM
- Sin opt-in `gemini_live`, no hay egress de audio a Google

## Permitido

- Metadatos: duración, overflows, RTF, device signature, model name, voice id
- Eventos efímeros por WebSocket en loopback
- Corpus de evaluación local acotado en `data/audio-eval/` (gitignored)
- Reconstrucción en RAM (`InMemoryPcmSink`) durante el harness 2B

## Redacción

`sanitize_for_audit` elimina claves `text`, `transcript`, `pcm`, `audio`, `samples`, `reply`, `message`, `prompt`, `content` aunque un evento esté en la allowlist.
