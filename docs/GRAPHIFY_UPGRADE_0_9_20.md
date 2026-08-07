# Graphify upgrade evaluation — 0.9.20 → 0.9.34

Date: 2026-08-07  
Evaluator: Phase 6 entry / upgrade chore  
Global Graphify left untouched at `0.9.20` (`C:\Users\sergi\.local\bin\graphify.exe`).

## Decision

**PIN = graphifyy==0.9.34** for Jarvis isolated runtime.

`0.9.35` smoke-matched `0.9.34` on code-only extraction metrics and was **not** promoted (release published same day; soak policy).

## Versions

| Role | Version | Install location |
|------|---------|------------------|
| Developer global | 0.9.20 | `~/.local/bin/graphify.exe` |
| Baseline eval | 0.9.20 | `data/runtime/tools/graphify-eval/0.9.20/` |
| Target eval + pin | **0.9.34** | eval + `data/runtime/tools/graphify/` |
| Smoke candidate | 0.9.35 | `data/runtime/tools/graphify-eval/0.9.35/` |

## Entry baseline (existing `graphify-out/`)

Before isolated re-extraction (incremental developer graph):

| Metric | Value |
|--------|-------|
| Version | 0.9.20 |
| Nodes | 1258 |
| Edges | 2765 |

## Fresh `--code-only --out` matrix

Command shape (each version using its isolated executable):

```text
graphify extract <repo> --code-only --out data/runtime/tools/graphify-eval/<ver>/out
```

`--out` verified: artifacts land in `<out>/graphify-out/graph.json`.

| Version | Nodes | Edges | EXTRACTED edges | INFERRED edges | Extract time |
|---------|-------|-------|-----------------|----------------|--------------|
| 0.9.20 fresh | 1236 | 2750 | 2252 | 498 | ~13.8 s |
| **0.9.34** | **1262** | **3048** | **2802** | **246** | ~8.7 s |
| 0.9.35 smoke | 1262 | 3048 | 2802 | 246 | ~8.2 s |

Delta 0.9.20 → 0.9.34 (fresh extracts): **+26 nodes / +298 edges**, with a large shift from INFERRED → EXTRACTED (desired).

Notable relation shifts:

| Relation | 0.9.20 | 0.9.34 |
|----------|--------|--------|
| calls | 618 | 627 |
| references | 560 | 610 |
| imports_from | 265 | 281 |
| imports | 34 | 230 |
| re_exports | (rare/absent in top) | 41 |
| indirect_call | 23 | 11 |

## Query / explain / path probes

Shared concepts present in both graphs: `ToolBroker`, `PolicyEngine`, `AiOrchestrator`, `MemoryService`.

| Probe | 0.9.20 | 0.9.34 | 0.9.35 |
|-------|--------|--------|--------|
| `query "ToolBroker policy"` | OK (184 nodes BFS) | OK (194; CLI token budget truncates display) | OK (194) |
| `explain ToolBroker` | OK degree 26 | OK degree 27; richer location metadata | Same as 0.9.34 |
| `path AiOrchestrator ToolBroker` (default) | 2 hops (undirected-style) | **No directed path** (intentional CLI change #2487) | Same |
| `path ... --undirected` | n/a | 2 hops found | n/a |
| Path output determinism (2 runs) | false (ordering variance) | **true** | true |

Material CLI behavior change (not a silent regression for Jarvis):

> `graphify path` becomes **direction-respecting by default** in 0.9.34 (#2487). Jarvis runtime will use `GraphJsonReader` and may search undirected / both directions intentionally for architectural orientation.

## Release notes considered

Upstream `graphify` / `graphifyy` 0.9.34 (2026-08-05) highlights used in this decision:

- Direction-respecting shortest path (#2487) with `--undirected` opt-in.
- Hyperedge merge/load integrity (#2484–#2486).
- C# receiver-typing correctness (#2472) — not relevant to Jarvis Python core, but part of the soaked release.

`0.9.35` published 2026-08-07 — observed only; identical code-only Jarvis extract metrics to 0.9.34; not pinned.

## Regressions

None material for Jarvis Phase 6 goals:

- code-only offline extraction works.
- `--out` reliable.
- Known symbols resolvable.
- More EXTRACTED / fewer INFERRED edges.
- Path default directedness is documented and handled by our reader policy.

## Privacy / isolation checks performed

- Global `graphify --version` remained `0.9.20` after every eval install and runtime pin install.
- Runtime metadata recorded SHA-256 of pinned executable.
- Query log disable env set during probes (`GRAPHIFY_QUERY_LOG_DISABLE=1`).
- No semantic backend, no Obsidian export, no MCP wired to Cursor.

## Follow-ups for implementation

1. Runtime path queries must not assume CLI default semantics — use `GraphJsonReader`.
2. Prefer undirected / mixed orientation for architectural “what depends on X?” unless the caller requests directed dependents.
3. Keep pin at 0.9.34 until a later phase re-runs the full matrix on a soaked candidate.
