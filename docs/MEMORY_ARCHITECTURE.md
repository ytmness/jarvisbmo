# Memory Architecture

```text
Operational Memory (SQLite) ≠ Human Memory (Markdown vault) ≠ AI Context (ContextPack)
```

- Vault: `%USERPROFILE%\Documents\Jarvis Vault` or `JARVIS_MEMORY_VAULT_PATH`
- Startup never creates vault; `memory-init` is explicit
- Index FTS5 at `data/runtime/memory/index.sqlite3` is derived only
- Pipeline: propose → Policy L2 → atomic write → verify → receipt → optional undo
