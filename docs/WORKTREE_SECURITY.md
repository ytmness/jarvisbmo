# Worktree Security

Date: 2026-08-07

## Purpose

Isolate candidate code changes from the user's main checkout and from Cursor's process cwd.

## `JARVIS_WORKTREE_ROOT`

| Item | Value |
|------|--------|
| Env | `JARVIS_WORKTREE_ROOT` |
| Default | `%LOCALAPPDATA%\ArchStack\Jarvis\worktrees` |
| Layout | `<root>/<project_id>/<session_id>` |
| Branch | `jarvis/<project_id>/<session-short-id>` |

`DeveloperWorkspaceService.ensure_outside_repo` rejects any resolved worktree path **inside** `repo_root` (`PATH_ESCAPE`).

## Isolation rules

1. Worktree created from fixed `base_commit` (HEAD at prepare time).
2. Source dirty tree is recorded (`source_dirty` / `SOURCE_WORKTREE_DIRTY`); Jarvis does **not** stash or clean the main checkout.
3. Git backend denylist: no `commit`, `stash`, `merge`, `cherry-pick`, `push`, `pull`, `fetch`, `rebase`, `reset`, `clean`.
4. Only `PatchApplier` writes into the worktree after ScopeGrant validation.
5. Removal via `worktree remove` + cleanup policy — never on core startup.

## Agent workspace (disposable)

| Item | Value |
|------|--------|
| Env | `JARVIS_AGENT_WORKSPACE_ROOT` |
| Default | `%LOCALAPPDATA%\ArchStack\Jarvis\agent-workspaces\<session_id>` |
| Contents | Empty at create; Cursor `local.cwd` |
| Promotion | **Never** — mutations here are discarded |

Cursor does not receive the Git worktree as `cwd`. Any files Cursor creates in the agent workspace must not appear in the `CandidateChangeSet`.

## Related

ADR-0049, ADR-0050, ADR-0063 — `DECISIONS.md`. Tests: main checkout fingerprint, disposable-cwd garbage exclusion.
