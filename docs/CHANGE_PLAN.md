# Change Plan

Date: 2026-08-07

## Purpose

Document how Developer Mode turns a user request into an approved, scoped write grant.

## ChangePlan

Produced by the Planner (read-only) after graph/source analysis. Key fields:

| Field | Meaning |
|-------|---------|
| `change_plan_id` / `plan_hash` | Stable identity for L2 binding |
| `objective` / `interpretation` | What and how Jarvis understood |
| `project_id` / `base_commit` | Target binding |
| `predicted_files` / `predicted_new_files` / `scope` | Intended write paths |
| `commands_required` | Registered `command_id`s for validation |
| `tests_required` / `acceptance_criteria` | Expected verification |
| `risk_flags` / `unknowns` / `rollback_concept` | Human-facing risk |

Created via catalog tool **`developer.plan.request`** (L0) — no worktree, no ScopeGrant, no writes.

## Approval

Catalog tool **`developer.session.approve`** (L2, verbal confirmation).

Arguments bind `session_id`, `change_plan_id`, `plan_hash` so `argument_hash` seals the plan the user heard. Approval creates the worktree preparation path and a `DevelopmentScopeGrant`.

Reject / cancel transitions to `REJECTED` / `CANCELLED` without granting write.

## DevelopmentScopeGrant

| Field | Binding |
|-------|---------|
| `project_id` + `base_commit` | Source identity |
| `change_plan_id` + `plan_hash` | Approved plan |
| `allowed_path_scopes` / `forbidden_scopes` | Path ACLs |
| `max_files` / `max_diff_lines` | Size caps (defaults 20 / 1500) |
| `allowed_operations` | `modify_file`, `create_file` only |
| `allowed_command_ids` | SafeCommandRunner allowlist for this session |
| `expires_at` / `confirmation_id` | Time + confirmation replay protection |

Grant is invalidated if project, base commit, or plan hash diverge. Expired grants reject patches.

## Scope expansion

If a patch needs paths outside the grant, Jarvis emits `ScopeExpansionProposal` and stops (`SCOPE_EXPANSION_REQUIRED`) — no silent widen.

## Related

`PERMISSIONS.md`, `TOOL_CATALOG.md` § developer tools, ADR-0051.
