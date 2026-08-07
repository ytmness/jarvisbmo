# Source Context Release

`SourceSnippetService` releases code only when:

1. Path comes from a `GraphContextPack` source ref
2. Resolved path stays inside registered `repo_root` (realpath)
3. Extension allowlisted; not binary / `.env` / `.git`
4. Line range + char budgets apply
5. Local secret scanner runs; hits are redacted

No free filesystem read tool for Cursor in Phase 6. No writes.
