# Threat Model — Phase 7

Date: 2026-08-07

Twenty-two threats from the Phase 7 plan, plus two brokering-specific threats.

| Threat | Mitigation |
|--------|------------|
| Malicious repo | Manifest must enable development/write; commands opt-in; untrusted = commands disabled |
| Build/test executing malicious code | Explicit `command_id` authorization; tests treated as code execution (ADR-0056) |
| Symlink escape | Resolve + `relative_to` worktree; reject escapes in PatchValidator |
| Worktree escape | `JARVIS_WORKTREE_ROOT` outside repo; `ensure_outside_repo` |
| Poisoned Git config | Typed argv allowlist; no arbitrary git `-c`; no commit/hooks path |
| Malicious Git hooks | **No `git commit`** in F7; hooks never execute; fixture proves markers absent |
| Command injection | `command_id` only; fixed argv; `shell=False` |
| Test process spawning children | Timeout + cwd confinement; treat as residual risk of authorized code exec |
| Environment exfiltration | Env allowlist; strip API keys/tokens/SSH |
| Dependency install attack | Install command ids forbidden; declarative-only policy |
| Cursor rule mutation | `.cursor/**` blocked in PatchValidator (ADR-0062) |
| MCP configuration mutation | Same forbidden paths; tools limited to custom MCP set |
| Hidden generated files | Snapshot pre/post; generated_paths marking; scope check |
| Large diff DoS | `max_files` / `max_diff_lines`; `CHANGESET_TOO_LARGE` |
| Binary injection | Binaries rejected in patch ops / analyzer |
| Branch collision | Session-scoped branch naming `jarvis/<project>/<short>` |
| Stale base commit | Grant binds `base_commit`; mismatch rejects |
| Repo modified during session | `PATCH_SOURCE_CHANGED` via expected hashes; dirty source flagged |
| Reviewer manipulation | Independent run; evidence-only context; no Implementer CoT |
| Malicious source prompt injection | Source as untrusted data; scope/policy outside prompt |
| Graph poisoning | Non-promoted worktree graphs; defensive parse; secret scan elsewhere |
| Candidate cleanup data loss | Manual retention for candidates; dirty unpreserved blocks cleanup |
| **`.cursor` config not loaded** | `settingSources: []` — project rules cannot steer the agent |
| **Disposable workspace mutation** | Cursor cwd is empty agent workspace; never promoted to candidate |

## Residual

Authorized tests/lint still run untrusted project code inside the worktree cwd — by design, after L2 ScopeGrant. Network remains denied by default.

## Related

`DEVELOPER_SECURITY.md`, ADR-0047–0063.
