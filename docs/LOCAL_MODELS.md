# Modelos locales (Whisper)

## Ubicación

`data/models/whisper/<modelo>/` + `<modelo>.manifest.json` (nombre, fuente, hashes, licencia, `verified`).

Permitidos: `tiny`, `base`, `small`.

## Comandos

```powershell
.\.venv\Scripts\python.exe scripts\whisper_models.py list
.\.venv\Scripts\python.exe scripts\whisper_models.py install small
.\.venv\Scripts\python.exe scripts\whisper_models.py verify small
```

API: `/v1/audio/models`, `/install`, `/verify`.

## Benchmark local (CPU i5-11400F)

Corpus Sabina en `data/audio-eval/` (4 frases: es, confirmación, inglés técnico, mixto).

| Modelo | avg RTF | avg match |
|--------|---------|-----------|
| tiny   | ~0.12   | ~0.65     |
| base   | ~0.36   | ~0.69     |
| small  | ~0.54   | ~0.85     |

**Modelo activo por defecto: `small`** (`JARVIS_WHISPER_MODEL=small`).

Motivo: mejor coincidencia en español + términos técnicos, RTF media < 1.0 en CPU.  
Si la máquina objetivo no alcanza RTF aceptable, bajar a `base` sin falsear el Pass.

## Licencias (inventario)

- Código Jarvis: Proprietary ArchStack LLC
- faster-whisper / CTranslate2: MIT
- Weights Whisper community (Systran faster-whisper-*): MIT-compatible community
- silero-vad: MIT / ONNX bundado en el wheel
- onnxruntime: MIT
- sounddevice / PortAudio: MIT
- SAPI / Windows: runtime del SO
