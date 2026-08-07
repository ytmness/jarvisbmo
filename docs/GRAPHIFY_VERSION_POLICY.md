# Graphify Version Policy

## Pin

| Field | Value |
|-------|-------|
| Package (PyPI) | `graphifyy` |
| CLI | `graphify` |
| Phase 6 pin | **0.9.34** |
| Install mode | Isolated `uv tool` under `data/runtime/tools/graphify/` |
| Config | [`config/toolchain/graphify.toml`](../config/toolchain/graphify.toml) |
| Bootstrap | [`scripts/install-graphify-runtime.ps1`](../scripts/install-graphify-runtime.ps1) |
| Remove | [`scripts/remove-graphify-runtime.ps1`](../scripts/remove-graphify-runtime.ps1) |

## Separation of concerns

```text
Global Graphify (e.g. ~/.local/bin/graphify.exe)
    → developer tooling / Cursor skill only

Jarvis isolated Graphify (data/runtime/tools/graphify)
    → Jarvis runtime only

graphify-eval/<version>/
    → compatibility testing only
```

Rules:

1. Runtime **never** resolves `shutil.which("graphify")` as primary lookup.
2. Runtime **never** falls back to the global install.
3. `.venv` must **not** contain Graphify as an application dependency.
4. Runtime never downloads packages during query/startup (`uvx` forbidden at query time).
5. Upgrade evaluation uses isolated `graphify-eval/<version>/` directories.
6. Prefer exact version pins (`graphifyy==X.Y.Z`), never floating `latest`.

## Promotion rules

Baseline → evaluate target with full matrix → optional smoke on newer candidate.

| Role | Version (Phase 6) |
|------|-------------------|
| Known baseline | 0.9.20 |
| Official target / pin | **0.9.34** |
| Observed candidate (smoke only) | 0.9.35 |
| Fallback | 0.9.20 |

Promotion of a newer candidate requires:

1. Concrete benefit or fix over the pin.
2. Full compatibility + security matrix (not smoke only).
3. ADR documenting the exception.
4. Pin file update in git.

## Runtime extraction policy

- Always `--code-only`.
- Prefer `extract ... --out <candidate_dir>` (writes `<candidate_dir>/graphify-out/`).
- Do **not** use semantic backends, embeddings, cloud graph DBs, or `graphify --obsidian`.
- Do **not** enable `graphify watch` as a permanent daemon in Phase 6.
- Do **not** connect Graphify MCP to Cursor.
- Force `GRAPHIFY_QUERY_LOG_DISABLE=1` in the subprocess environment.

## Reconstruct

```powershell
pwsh -File scripts/install-graphify-runtime.ps1
jarvis-diag graph-runtime-status
```
