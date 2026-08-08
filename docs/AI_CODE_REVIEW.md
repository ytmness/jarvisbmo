# AI Code Review

Date: 2026-08-07

## Purpose

Independent read-only review of a validated candidate before presenting it to the user.

## Independence (ADR-0060 / ADR-0052)

| Rule | Detail |
|------|--------|
| Fresh run | New Cursor run / `reviewer_run_id`; clean context |
| No Implementer CoT | Reviewer does not receive implementer reasoning or raw tools transcript |
| Evidence only | ChangePlan, sanitized diff summary, `ValidationResult`s, `GraphDelta`, bounded source snippets |
| Read-only | No `jarvis.propose_patch`; no shell; `settingSources: []` |
| Subagents | Disabled |

## Output

`CodeReviewResult`:

- `findings[]` with severity `info` | `warning` | `blocking`
- `blocking` flag drives `READY_FOR_USER` vs `REVIEW_BLOCKED`
- `summary` for voice/UI

Blocking findings are copied onto `CandidateChangeSet.blocking_findings`.

## Budgets

Manifest `max_reviewer_passes` (default 2). Reviewer cannot merge or push; human decides next step.

## Related

`DEVELOPER_MODE_ARCHITECTURE.md`, `GRAPH_DELTA.md`, ADR-0061.
