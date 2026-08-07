# Phase 6 Implementation

Date: 2026-08-07

## Summary

Jarvis gained a **Graph Intelligence Plane**: Graphify is an isolated, pinned, code-only structural index. Runtime queries go through `CodeGraphService` → `CodeGraphBackend` → `GraphifyBackend`/`FakeCodeGraphBackend`, never directly from Cursor to Graphify CLI or `graph.json`.

## Delivered

| Area | Status |
|------|--------|
| Entry gate | Clean `main`; Phase 5 default green; Cursor credential **not rotated** (open risk) |
| Upgrade | Evaluated 0.9.20 → **pin 0.9.34**; 0.9.35 smoke only |
| Isolated toolchain | `config/toolchain/graphify.toml` + `scripts/install-graphify-runtime.ps1` |
| Contracts | `packages/graph-contracts` |
| Registry | `config/projects/jarvis.yaml` + `ProjectRegistry` |
| Artifacts | `data/runtime/graphs/<id>/{candidate,active,previous}` |
| Tool | Canonical `graphify.query` (L0) only |
| API/CLI | `/v1/graph/*`, `jarvis-diag graph-*` |
| Migration | `0006_graph_metadata.sql` |
| Tests | Default offline + `graphify_real` |

## Tool IDs

- Registered: `graphify.query`
- Not registered: `graphify.refresh`, `graphify.explain`, `graphify.path`, `graph.*`

## Default modes

- `JARVIS_GRAPH_MODE=fake` (tests/default)
- `JARVIS_GRAPH_MODE=graphify` (isolated runtime)
- `update_policy=manual`

## Open risks

1. Cursor API key rotation still pending.
2. Full Jarvis extract is slower than incremental `graphify update` (by design: `--out` extract for atomic promotion).
