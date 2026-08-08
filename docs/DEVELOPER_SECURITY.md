# Developer Security

Date: 2026-08-07

## Purpose

Summarize Phase 7 security controls for Developer Mode. Full threat table: `THREAT_MODEL_PHASE_7.md`.

## Control highlights

| Control | Mechanism |
|---------|-----------|
| Cursor ≠ filesystem | Brokered patches; `PatchApplier` only (ADR-0047) |
| `.cursor` not loaded | `settingSources: []` |
| `.cursor/**` not writable | PatchValidator hard deny |
| Main checkout immutable | No Cursor cwd on repo; integrity tests |
| Worktree outside repo | `JARVIS_WORKTREE_ROOT` + realpath check |
| Disposable workspace | Mutations never promoted |
| ScopeGrant | L2 + path/command/expiry binding |
| No free shell | Cursor shell denied; SafeCommandRunner only |
| No installs / network | Denied by default |
| No git commit / remotes | GitBackend denylist; hooks never run |
| Secrets | Scan on patches + changeset; `.env` forbidden |
| Audit | Metadata only; DROP_KEYS for patch/diff/source |
| Subagents | Disabled |

## Catalog surface

Only `developer.plan.request` and `developer.session.approve`. No `dev.*` / `git.*` / raw shell tools.

## Related

`WORKTREE_SECURITY.md`, `PATCH_BROKERING.md`, `SAFE_COMMAND_RUNNER.md`, tests in `tests/security/test_phase7_developer_security.py`.
