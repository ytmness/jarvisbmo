# SKILL_PERSISTENCE

## SQLite (`0011_learned_skills.sql`)

Tablas: `learned_skills`, `learned_skill_versions`, `learned_aliases`, `application_enrollments`, `skill_execution_receipts`, `behavior_correction_proposals`, `vocabulary_corrections`, `persona_preference_overrides`, `learning_adaptation_stats`.

Sin credentials, scripts, audio ni conversaciones completas.

## Archivos

- Usuario: `data/skills/*.yaml`, `data/windows/apps/*.yaml` (gitignored)
- Built-in (reservado): `config/skills/` si se añaden en el futuro

## Versionado / undo

Cada save incrementa `version` y archiva snapshot. `disable` / “olvida esa rutina” desactiva con confirmación conversacional.
