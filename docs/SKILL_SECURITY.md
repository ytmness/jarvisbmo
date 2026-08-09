# SKILL_SECURITY

- Skills = `UNTRUSTED_PERSISTED_CONFIGURATION` en cada load/startup.
- Schema validation + canonical Tool IDs + risk recompute.
- Path confinement, rechazo de symlinks/junctions, atomic writes, checksums, backups `.bak`.
- `ReservedPhraseRegistry` impide sombrear safety (`detente`, `duerme`, confirm/deny…).
- Sin recursion skill→skill.
- `LearningAuthority.LOCAL_USER_EXPLICIT` obligatorio para persistencia.
- WebContext / MemoryContext / VisualContext no pueden crear proposals.
- Nunca persistir `skip_confirmation` / `override_policy` / `admin` / `allow_shell`.
