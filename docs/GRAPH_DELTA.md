# Graph Delta (Developer Mode)

Date: 2026-08-07

## Purpose

Compare structural graphs before/after a candidate change without promoting worktree artifacts into the main ProjectRegistry.

## Locations

| Artifact | Path |
|----------|------|
| Session worktree graph | `data/runtime/developer/<session_id>/graphs/` (typically `graph.json`) |
| Baseline | Active project graph under `data/runtime/graphs/<project_id>/` |

Built with Graphify runner **cwd = worktree**, output confined to the developer session directory. Not promoted to `active` registry slots.

## GraphDelta fields

- `added_nodes` / `removed_nodes`
- `added_edges` / `removed_edges`
- `changed_relationships`
- `affected_regions`
- `summary`

Confidence labels from Graphify are preserved where available; inferred edges stay advisory.

## Consumers

Fed to the Reviewer as deterministic evidence and stored (metadata / summary) on the session and `CandidateChangeSet`. Full graph JSON remains runtime-local and gitignored.

## Modes

Offline tests use `FakeCodeGraphBackend` / stub builds. Real extract uses isolated Graphify (`JARVIS_GRAPH_MODE=graphify`) when enabled.

## Related

ADR-0059, `GRAPH_INTELLIGENCE_ARCHITECTURE.md`, `GRAPHIFY_RUNTIME.md`.
