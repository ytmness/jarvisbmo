# Patch Brokering

Date: 2026-08-07

## Decision

**Cursor authors; Jarvis applies.** Model output is not filesystem capability. Normative ADR: **ADR-0047** in `DECISIONS.md` (plus ADR-0048 no-commit, ADR-0049 worktree-only writes).

## Why

`@cursor/sdk` 1.0.27 has no path-level allow/deny on `Agent.create`. `permissions.json` is not a primary FS boundary. Loading `settingSources: ["project"]` would trust arbitrary `.cursor/*`.

## Mechanism

1. Cursor runs with `settingSources: []` and `local.cwd` = disposable agent workspace.
2. Implementer requests source via **`jarvis.source.request`** → `SourceSnippetService` (bounded, session-scoped).
3. Implementer emits **`jarvis.propose_patch`** → `PatchProposal` (`modify_file` / `create_file` only).
4. **`PatchValidator`**: grant identity, relative paths, realpath-in-worktree, extension allowlist, forbidden paths (`.git/**`, `.cursor/**`, `.env*`, keys, `data/runtime/**`), unified-diff structure, `expected_source_hash`, secret scan, size limits.
5. **`PatchApplier`**: sole write authority; root from session worktree; snapshot → apply → hash verify → rollback on partial failure; idempotent by `proposal_id`.
6. Results to model: `accepted | rejected | scope_expansion_required | source_changed | validation_failed`.

## Not Tool Catalog IDs

`jarvis.source.request` and `jarvis.propose_patch` are adapter frontier custom tools (like `jarvis.propose_tool`). Catalog tools remain only `developer.plan.request` and `developer.session.approve`.

## Explicit non-goals (F7)

No Cursor direct write to worktree or main. No `git commit`. No merge/push. Future SDK sandbox ACLs would need a new ADR to revisit direct-write.

## Related

`DEVELOPER_MODE_ARCHITECTURE.md`, `CHANGESET_VALIDATION.md`, `WORKTREE_SECURITY.md`.
