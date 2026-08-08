# Developer Mode Architecture

Date: 2026-08-07

## Purpose

Describe how Jarvis plans, authorizes, applies, tests, and reviews code changes without giving Cursor filesystem authority over the main checkout or the Git worktree.

## Brokered patch flow

```mermaid
flowchart TD
  User[Usuario] --> Orch[DeveloperOrchestrator]
  Orch --> Graph[CodeGraphService]
  Orch --> Snip[SourceSnippetService]
  Orch --> Planner["Planner run (read-only)"]
  Planner --> Plan[ChangePlan]
  Plan --> Approve["Aprobacion L2 developer.session.approve"]
  Approve --> Grant[DevelopmentScopeGrant]
  Grant --> WS[DeveloperWorkspaceService]
  WS --> WT["Git worktree aislado"]
  Orch --> Impl["Implementer run (cwd = agent workspace)"]
  Impl -->|jarvis.source.request| Snip
  Impl -->|jarvis.propose_patch| Val[PatchValidator]
  Val --> App[PatchApplier]
  App --> WT
  WT --> Analyzer[ChangeSetAnalyzer]
  Analyzer --> Runner[SafeCommandRunner]
  Runner --> Delta[GraphDeltaService]
  Delta --> Reviewer["Reviewer run (read-only, clean context)"]
  Reviewer --> Cand[CandidateChangeSet]
```

## Roles

| Role | Profile | Writes FS? | Notes |
|------|---------|------------|-------|
| Planner | `developer-planner` | No | Emits `ChangePlan` from graph/source evidence |
| Implementer | `developer-implementer` | No (Jarvis applies) | Only role with `jarvis.propose_patch` |
| Reviewer | `developer-reviewer` | No | New run; no Implementer chain-of-thought |

All three: `settingSources: []`, `allow_subagents=false`, shell/edit/write/read/grep/glob/ls denied; tools limited to MCP custom tools.

## Worktree vs agent workspace

| Location | Owner | Purpose | Promoted? |
|----------|-------|---------|-----------|
| Git worktree under `JARVIS_WORKTREE_ROOT` | Jarvis / `PatchApplier` | Candidate code on branch `jarvis/<project>/<session-short>` | Yes (as uncommitted candidate) |
| Agent workspace under `JARVIS_AGENT_WORKSPACE_ROOT` | Cursor `local.cwd` | Disposable empty cwd | **Never** |

Hard invariants:

- Only `PatchApplier` mutates the worktree; root comes from session resolution, never caller args.
- Main checkout is never modified by Developer Mode.
- No `git commit` in Phase 7 (ADR-0048).

## Normative tools

Catalog (broker): `developer.plan.request`, `developer.session.approve`.
Frontier custom tools (adapter ↔ orchestrator): `jarvis.source.request`, `jarvis.propose_patch`.

## See also

`PATCH_BROKERING.md`, `DEVELOPMENT_SESSIONS.md`, `WORKTREE_SECURITY.md`, `DECISIONS.md` ADR-0047–0063.
