# Arquitectura de audio

```mermaid
flowchart LR
  Mic[Dispositivo entrada] --> Cb[Callback sounddevice]
  Cb --> Ring[RingBuffer acotado]
  Ring --> Vad[Silero VAD ONNX]
  Vad --> Utt[Utterance en memoria]
  Utt --> Tx[faster-whisper local]
  Tx --> Core[jarvis-core SM + broker]
  Core --> Tts[SAPI COM es-MX]
  Tts --> Spk[Salida]
  Core --> Bus[EventBus]
  Bus --> Eph[WS efímero]
  Bus --> Aud[Auditoría allowlist]
```

## Fronteras de confianza

- Callback de captura: solo copia de frames; sin VAD/STT/logging.
- Overflow: descarta el frame más antiguo, emite `audio.buffer.overflow`, incrementa métrica.
- Dispositivos se resuelven por **signature** (host API + nombre + canales + rate), no por índice PortAudio solo.
- Transcriber solo carga rutas locales verificadas (`local_files_only=True`).
- TTS vía COM `SAPI.SpVoice` — sin shell y sin interpolar texto en comandos.
- Un pipeline activo por sesión; cancelación vía `audio.stop` / API / CLI.

## Turno de voz (ADR-0093)

- Cierre de turno: `silence_to_end_ms = 1500`. Pausas naturales no cortan la frase.
- Lectura completa: `tts_max_chars = 0` (sin límite). La respuesta se lee íntegra; no hay frase de relleno por longitud.
- Antes de TTS, `for_speech()` quita markdown/tablas/URLs para que Sabina no lea asteriscos ni pipes (ADR-0094).
- Ritmo por defecto: `SpeechRequest.rate = +1` (un poco más fluido, no más lento).
- `SAPI.SpVoice` se espera con `WaitUntilDone(50)`; leer `Status.RunningState` justo después de `Speak` no es fiable y cortaba el audio.
- Barge-in por palabra clave (ADR-0095): durante `SPEAKING`, tras una gracia corta, el mic captura un utterance, lo transcribe y solo corta si coincide con `detente` / `para` / `basta` / `deja de hablar` (etc.). El eco del altavoz ya no basta para auto-cortar.
- Memoria corta de chat: `AiOrchestrator.session_turns` retiene turnos recientes en RAM por sesión y los antepone al prompt; no se persisten en SQLite (ADR-0095).
- `half_duplex` sigue aplicando al bucle de captura del turno; barge-in solo actúa durante `SPEAKING`.

## Fase 10 — Conversational UX (resumen)

- `ConversationSession`: turnos sucesivos en `CONVERSATION_ACTIVE` con timeout → `DORMANT`; sueño por voz (`VoiceSleepMatcher`).
- Wake: `WakeWordBackend` con **`PushToTalkWakeBackend` por defecto**; carga local solo con `commercial_use_verified` (ADR-0096).
- Keyword barge-in (ADR-0095): gracia **1500 ms**, `min_energy` **0.085**, VAD **threshold + 0.45**.
- `LatencyTrace` instrumenta `speech_end → first_audio` (y spans asociados).
- `TtsQueue` + `SpeechFormatter`: chunking por oración, orden garantizado, cancelación en cascada; SAPI sigue como motor provisional (ADR-0097).

Detalle de producto: [CONVERSATIONAL_UX.md](CONVERSATIONAL_UX.md).

## Depuración local

`JARVIS_VOICE_DEBUG=1` añade `debug.transcript` y `debug.reply` a la respuesta de `POST /v1/audio/capture/start`. Es solo para diagnóstico en la máquina del desarrollador: no genera eventos y no llega a SQLite (ver `MEMORY_POLICY.md`).
