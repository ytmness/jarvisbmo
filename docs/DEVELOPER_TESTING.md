# Developer Testing

Date: 2026-08-07

## Markers (`pyproject.toml`)

| Marker | Meaning | Default |
|--------|---------|---------|
| *(none)* | Offline F7 unit / integration / security | Selected |
| `developer_real` | Real Git + worktrees on temp fixture; **simulated** Cursor | Deselected |
| `cursor_developer_real` | Real Cursor SDK after credential rotation | Deselected |

Also deselected by default (existing): `hardware`, `cursor_real`, `windows_real`, `memory_real`, `obsidian_real`, `graphify_real`.

## Fixtures

- Template: `tests/fixtures/developer_repo_template/` (discount bug, layers, fake `.env`, out-of-scope file, protected `.cursor/rules`, fake malicious hooks).
- Builder: `tests/fixtures/developer_repo.py` → `git init` copy in a temp dir.

## Offline vs real

| Mode | Env / runners |
|------|----------------|
| Offline | `JARVIS_GIT_MODE=fake`, `JARVIS_COMMAND_MODE=fake`, `JARVIS_CURSOR_MODE=simulated`, `JARVIS_GRAPH_MODE=fake` |
| `developer_real` | Real git/worktrees; still simulated adapter |
| `cursor_developer_real` | Requires rotated `CURSOR_API_KEY`; skipped until then |

```powershell
# Default (includes Phase 7 offline)
.\.venv\Scripts\python.exe -m pytest -q

# Real Git/worktrees (simulated Cursor)
pytest -m developer_real

# Real Cursor (after rotation)
# $env:CURSOR_API_KEY = "..."
# pytest -m cursor_developer_real
```

## Coverage themes

Contracts & state machine · scope / grant expiry · patching / idempotency · command registry · secret scan · fix loop · reviewer isolation · cleanup · main checkout integrity · disposable cwd garbage · static “no git commit” · voice E2E offline keywords.

## Related

`PHASE_7_IMPLEMENTATION.md`, `PHASE_7_ENTRY_GATE.md`.
