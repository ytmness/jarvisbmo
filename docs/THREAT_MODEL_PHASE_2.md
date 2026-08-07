# Threat model — Fase 2

## Activos

- Audio en memoria (utterances)
- Modelos locales en disco
- Token de sesión API
- Metadatos de auditoría

## Amenazas mitigadas

| Amenaza | Mitigación |
|---------|------------|
| Exfiltración de voiceprints / audio | No persistir PCM; allowlist de eventos |
| Prompt injection vía TTS/shell | SAPI COM sin shell |
| Descarga sorpresa de modelos | install explícito; `local_files_only` |
| Binding remoto | API solo 127.0.0.1 |
| Diagnostics en prod | Registro gated por `JARVIS_ENV` |
| Confirmación por LLM | Gramática determinista local |

## Residual

- Malware local con acceso al proceso del usuario puede leer RAM/micrófono OS-level (fuera del modelo de amenaza de app)
- Corpus `data/audio-eval` en disco del desarrollador
