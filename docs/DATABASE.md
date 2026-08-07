# DATABASE.md

## Motor

SQLite + WAL en `data/database/jarvis.sqlite3` (no versionado).

## Migraciones

- Directorio: `services/jarvis-core/src/jarvis_core/persistence/migrations/`
- Numeradas: `0001_init.sql`, `0002_audio_metadata.sql`
- Tabla `schema_migrations(version, applied_at)`
- API: `Database.migrate()` idempotente
- Bootstrap: `scripts/bootstrap.ps1`

## Tablas

`sessions`, `requests`, `executions`, `policy_decisions`, `confirmations`, `audit_events`, `errors`, `schema_migrations`,

Fase 2: `audio_config`, `audio_devices_selected`, `audio_models`, `audio_benchmarks`, `audio_metrics`

## Qué no se guarda

Audio, capturas, contraseñas/tokens en claro (solo `token_hash` de sesión), contenido completo de archivos, conversaciones completas, vault Obsidian, respuestas completas del modelo, **transcripciones completas**, **texto TTS**, PCM/WAV.

## Auditoría

Solo event_types allowlisted (ver `audit_policy.py`). `audit_events.event_hash` encadena con `previous_event_hash` sobre payload **ya redactado** (sin texto de audio).
