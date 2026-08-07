# Privacidad de audio

## Prohibido por defecto

- Guardar PCM / WAV / MP3 de captura en SQLite o logs
- Guardar transcripción completa o texto TTS en auditoría
- Enviar audio a servicios de nube
- Descargar modelos en el arranque del daemon

## Permitido

- Metadatos: duración, overflows, RTF, device signature, model name, voice id
- Eventos efímeros por WebSocket en loopback
- Corpus de evaluación local acotado en `data/audio-eval/` (gitignored)

## Redacción

`sanitize_for_audit` elimina claves `text`, `transcript`, `pcm`, `audio`, `samples`, `reply`, `message`, `prompt`, `content` aunque un evento esté en la allowlist.
