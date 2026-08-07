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
