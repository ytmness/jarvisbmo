# Pruebas de audio

## Suite normal (sin hardware)

```powershell
$env:JARVIS_AUDIO_MODE="fake"
$env:JARVIS_ENV="test"
.\.venv\Scripts\python.exe -m pytest tests -q
```

Fakes: captura, VAD energía, transcriber, TTS, enumerador, model manager.

## Suite hardware (manual)

```powershell
.\.venv\Scripts\python.exe -m pytest tests/hardware -m hardware -q
```

Requiere micrófono/bocinas/voces SAPI/modelo opcional.

## Seguridad cubierta

- Sin descarga en arranque
- Sin persistencia de texto/PCM
- Sin wake word
- `diagnostics.*` ausentes en production
- Solo loopback
