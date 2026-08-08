# Development Sessions

Date: 2026-08-07

## Purpose

Define `DeveloperSession` — the long-lived unit of work for Developer Mode — including its state machine, fields, and retention.

## State machine

Statuses (`DeveloperSessionStatus`):

`CREATED` → `ANALYZING` → `PLANNED` → `WAITING_APPROVAL` → `PREPARING_WORKTREE` → `IMPLEMENTING` → `VALIDATING` → `TESTING` → `REVIEWING` → `READY_FOR_USER`

Terminal / side paths: `TESTS_FAILED`, `REVIEW_BLOCKED`, `SCOPE_VIOLATION`, `SECRET_BLOCKED`, `REJECTED`, `CANCELLED`, `FAILED` → `CLOSED`.

Fix loop: `VALIDATING` / `TESTING` may return to `IMPLEMENTING` while `fix_iterations < max_fix_iterations` (default 3).

Transitions are enforced via `VALID_TRANSITIONS` / `can_transition` in `jarvis_developer_contracts`.

## Core fields

| Field | Role |
|-------|------|
| `session_id` | Opaque id (`dev_…`) |
| `project_id` | Registry project |
| `user_request` | Natural-language task |
| `base_commit` / `base_branch` | Source HEAD binding |
| `worktree_path` / `worktree_branch` | Isolated Git worktree |
| `agent_workspace_path` | Disposable Cursor cwd |
| `change_plan` / `change_plan_id` | Planner output |
| `scope_grant` | Post-L2 write authority |
| `status` | State machine current |
| `expires_at` | Session TTL (manifest `session_ttl_hours`, default 24) |
| `candidate` | Final `CandidateChangeSet` |
| `usage` | Runs / fix iterations / tokens |
| `applied_proposal_ids` | Idempotency |
| `validation_results` / `graph_delta` / `review_result` | Evidence |

Persistence (`0007_developer_sessions.sql`) stores **metadata only** — no full diffs, source, prompts, or secrets.

## Retention / cleanup

`DeveloperSessionCleanup`:

| Class | Policy |
|-------|--------|
| Candidate / `READY_FOR_USER` | Manual until user decision |
| `CLOSED` | Eligible after **24h** if no unpreserved dirty worktree |
| `FAILED` (and similar) | Eligible after **72h** with same dirty guard |
| Startup | Inventory only — **never** destructive |

Dirty worktree without a recorded candidate → `WORKTREE_HAS_UNPRESERVED_CHANGES` blocks cleanup.

## Related

`DEVELOPER_MODE_ARCHITECTURE.md`, `CHANGE_PLAN.md`, `WORKTREE_SECURITY.md`.
