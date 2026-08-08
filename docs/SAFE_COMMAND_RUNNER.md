# Safe Command Runner

Date: 2026-08-07

## Purpose

Execute project validation commands (tests, lint, typecheck, build) without model-authored argv or shells.

## Model surface

The model / API may only request a registered **`command_id`**. Never a free-form command line. Unregistered ids → `COMMAND_NOT_REGISTERED`.

## Implementation

Package `integrations/commands` (`jarvis_commands`):

| Piece | Role |
|-------|------|
| Registry (YAML / code) | Maps `command_id` → executable, fixed argv, timeout, env allowlist |
| `SafeCommandRunner` | `shell=False`, cwd forced to worktree, output caps |
| `FakeCommandRunner` | Offline tests |

Forbidden ids include `npm_install`, `pip_install`, `uv_add`, `pnpm_add`, `yarn_add`, `shell`, `git_commit`, `git_push`.

## Policies (Phase 7)

| Policy | Rule |
|--------|------|
| Network | **Denied** by default (`network_policy=denied`) → `NETWORK_ACTION_REQUIRED` if needed |
| Dependencies | Declarative file edits may enter the candidate; **no** install commands run |
| Secrets in env | Strip `CURSOR_API_KEY`, tokens, SSH socks, cloud keys |
| Exit codes | Recorded in `ValidationResult`; only Jarvis declares "tests passed" |
| Git | Not used for remote ops; validation may use allowlisted git via GitBackend separately |

## Tests as code execution

`pytest` / `npm test` execute repository code. Manifests must opt in with explicit `command_id`s. Untrusted projects: leave command lists empty / disabled.

## Modes

| Env | Behavior |
|-----|----------|
| `JARVIS_COMMAND_MODE=fake` (default tests) | `FakeCommandRunner` |
| real | `SafeCommandRunner` against registered commands |

## Related

ADR-0055–0058, `CHANGESET_VALIDATION.md`.
