# Phase 7 Implementation

Date: 2026-08-07

## Summary

Jarvis gained **Developer Mode**: isolated Git worktrees, Planner / Implementer / Reviewer runs, and brokered patch application. Cursor authors `PatchProposal`s; Jarvis alone validates and materializes changes via `PatchApplier`. Phase 7 ends at a `CandidateChangeSet` — **no git commit**, merge, or push.

## Entry gate

| Item | Status |
|------|--------|
| Clean `main` | Recorded in `PHASE_7_ENTRY_GATE.md` |
| Cursor credential rotation | **Deferred** to final phase (open risk) |
| Default validation | Offline: FakeGit, SimulatedCursor, FakeCodeGraph, FakeCommandRunner |
| `developer_real` | Real Git/worktrees + simulated adapter (optional marker) |
| `cursor_developer_real` | Written, **deselected** until credential rotation |

See `PHASE_7_ENTRY_GATE.md`.

## Delivered

| Area | Status |
|------|--------|
| Contracts | `packages/developer-contracts` |
| Git / worktrees | `integrations/git` + `DeveloperWorkspaceService` |
| Commands | `integrations/commands` (`SafeCommandRunner`) |
| Patch pipeline | `PatchValidator` + `PatchApplier` |
| Orchestration | `DeveloperOrchestrator` state machine |
| Graph delta | Worktree graphs under `data/runtime/developer/` |
| Persistence | Migration `0007_developer_sessions.sql` (metadata only) |
| API / CLI | `/v1/developer/*`, `jarvis-diag dev-*` |
| Catalog tools | `developer.plan.request` (L0), `developer.session.approve` (L2) only |
| Adapter frontier | `jarvis.source.request`, `jarvis.propose_patch` (session custom tools, not catalog) |
| `settingSources` | `[]` — project `.cursor` not loaded |

## Architecture (pointer)

Brokered flow, roles, and worktree vs agent workspace: `DEVELOPER_MODE_ARCHITECTURE.md`.
ADRs: `DECISIONS.md` ADR-0047 … ADR-0063.

## API / CLI

| Surface | Examples |
|---------|----------|
| HTTP | `GET /v1/developer/status`, `POST /v1/developer/plan`, `…/approve`, `…/validate`, `…/review`, `…/cleanup` |
| CLI | `dev-status`, `dev-projects`, `dev-plan`, `dev-approve`, `dev-session`, `dev-diff`, `dev-test`, `dev-review`, `dev-cancel`, `dev-cleanup` |

No `repo_path` or free-form `command` on these endpoints.

## Tests (concept)

| Suite | Marker / path | Default? |
|-------|---------------|----------|
| Offline unit + integration + security | `tests/unit/test_phase7_*`, `tests/integration/test_phase7_*`, `tests/security/test_phase7_*` | Yes |
| Real Git / worktrees | `-m developer_real` | Deselected |
| Real Cursor SDK | `-m cursor_developer_real` | Deselected (credential gate) |
| Voice E2E offline | `test_phase7_voice_developer.py` | Yes (simulated) |

Default collection grows with Phase 7 offline tests; real markers stay behind `addopts` deselection (same pattern as `graphify_real` / `cursor_real`).

## Acceptance checklist status

| Criterion group | Status |
|-----------------|--------|
| Offline Developer Mode (brokered patches, scope, SafeCommandRunner, candidate, no commit) | **Complete** |
| `developer_real` path available | Implemented (run manually) |
| `cursor_developer_real` + credential rotation | **Deferred** |
| Merge / push / deploy | Out of scope (pass by design) |

Full checklist: `ACCEPTANCE_CRITERIA.md` § Fase 7.

## Open risks

1. Cursor API key rotation still pending.
2. No path-level FS ACL in `@cursor/sdk` 1.0.27 — brokering is the hard boundary (ADR-0047).
3. Real Cursor Developer Mode blocked until rotation.
