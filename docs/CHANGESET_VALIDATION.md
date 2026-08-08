# ChangeSet Validation

Date: 2026-08-07

## Purpose

Turn a worktree diff into structured evidence before AI review and candidacy.

## ChangeSetAnalyzer

Produces a `ChangeSet` (no full diff persistence):

- Added / modified / deleted / renamed paths
- Line counts (+/−), binary changes
- `diff_hash`
- Scope violations, sensitive paths, generated paths

## Pipeline (`ValidationPipeline`)

Order:

1. **Size** — `max_files` / `max_diff_lines` → `CHANGESET_TOO_LARGE` (no truncate / fake pass)
2. **Scope** — grant + forbidden/sensitive → `OUT_OF_SCOPE_MUTATION`
3. **Secret scan** — added/new file content → `SECRET_DETECTED_IN_CHANGESET`
4. **`git diff --check`** — whitespace / conflict markers
5. **Registered commands** — test / lint / typecheck / build `command_id`s via `SafeCommandRunner`

Each step yields a `ValidationResult`.

## Limits

From `DeveloperProjectManifest` / ScopeGrant (defaults): `max_changed_files=20`, `max_diff_lines=1500`, `max_fix_iterations=3`, `max_runs`, `max_patch_proposals`.

Snapshot pre/post: unexpected files → `OUT_OF_SCOPE_MUTATION` and session stop.

## Fix loop

On validation / test failure, orchestrator may return to `IMPLEMENTING` while `fix_iterations < max_fix_iterations`. Each iteration records usage and new proposal attempts. Exhausted → `VALIDATION_FAILED` / `TESTS_FAILED`.

## Related

`SAFE_COMMAND_RUNNER.md`, `AI_CODE_REVIEW.md`, ADR-0056.
