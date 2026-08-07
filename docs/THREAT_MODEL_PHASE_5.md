# Threat Model — Phase 5

| Threat | Mitigation |
|--------|------------|
| Prompt injection from note | Untrusted data delimiters; no capability change |
| Secret exfiltration | Scanner + restricted never to Cursor |
| Path traversal / junction | VaultLocator confines paths |
| Concurrent edits | Hash precondition / MEMORY_TARGET_CHANGED |
| Stale index | Rebuild/verify; Markdown is SoT |
| Cursor requests whole vault | Context budget + no FS workspace |
| Auto conversation memory | Disabled in Phase 5 |
