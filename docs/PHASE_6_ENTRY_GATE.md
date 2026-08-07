# Phase 6 Entry Gate Report

Date: 2026-08-07

## Preconditions

- Working tree: clean on `main` at `399853d`
- Branch: `main`
- Cursor credential rotation: **pending** (user confirmed not yet rotated; recorded as open risk; value never printed)
- Phase 6 suites are offline / `code-only` and do not require a real Cursor credential

## Default test suites (Phase 5 regression)

| Item | Value |
|------|-------|
| Command | `pytest` (default markers) |
| Passed | 104 |
| Failed | 0 |
| Deselected | 7 (`hardware`, `cursor_real`, `windows_real`, `memory_real`, `obsidian_real`) |
| Duration | ~5.5s |

Focused Phase 5 suites:

| Suite | Result |
|-------|--------|
| `tests/integration/test_phase5_memory.py` + `tests/security/test_phase5_memory_security.py` + `tests/unit` | 56 passed |

## Graphify baseline (global developer tooling)

| Item | Value |
|------|-------|
| Package | `graphifyy` |
| Version | `0.9.20` |
| Executable (global, not Jarvis runtime) | `C:\Users\sergi\.local\bin\graphify.exe` |
| Artifact | `graphify-out/graph.json` |
| Nodes | 1258 |
| Edges | 2765 |
| Directed | false |
| Commit recorded in graph | (see `built_at_commit` in `graph.json`) |

Note: `GRAPH_REPORT.md` may show cluster-only subset counts; baseline for Phase 6 uses raw `graph.json` node/edge lengths.

### Reference queries (0.9.20)

| Operation | Result (summary) | Latency |
|-----------|------------------|---------|
| `query "ToolBroker policy"` | BFS depth=2; starts `ToolBroker`, `PolicyEngine`; 99 nodes | ~585 ms |
| `explain "ToolBroker"` | Node in `broker.py` L20; degree 20; mixed EXTRACTED/INFERRED | ~554 ms |
| `path "AiOrchestrator" "ToolBroker"` | 4 hops via `AppContext` / `PolicyEngine` | ~606 ms |

## Open risks carried into Phase 6

1. Cursor API key still needs rotation by the user.
2. Global Graphify remains at 0.9.20 for developer tooling; Jarvis runtime will use an isolated pin (target evaluation: `0.9.34`).

## Gate decision

**OPEN — proceed with Phase 6 implementation.**
