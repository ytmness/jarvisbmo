# THREAT_MODEL_PHASE_11

Amenazas y mitigaciones:

| Amenaza | Mitigación |
|---|---|
| Skill file malicioso | Revalidación startup, schema forbid extra, Tool ID allowlist |
| Prompt injection enseñando | `LOCAL_USER_EXPLICIT` only; Web/Memory/Vision blocked |
| Tool alias poisoning | Solo Tool Catalog IDs |
| Shadowing safety | `ReservedPhraseRegistry` + safety router primero |
| Ambiguous trigger attacks | `AMBIGUOUS` → preguntar |
| App enrollment spoofing | Discovery local + confirmación; forbidden IDs |
| Policy downgrade persistence | Risk/policy re-eval cada ejecución |
| Stale capabilities | Startup validation → `SKILL_INVALID` |
| Infinite / recursive workflows | No skill→skill; `max_steps_per_skill` |
| Secrets in skill | Forbidden keys; no credential storage |
| Path traversal / symlink | `confine_path` |
| Social engineering vía web/memory | No learning authority |

Sin training cloud, fine-tuning remoto ni telemetría de conversaciones.
