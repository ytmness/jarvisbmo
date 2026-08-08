# Web Context Pack

Date: 2026-08-07

## Purpose

`WebContextPack` is the **only** web representation Cursor may consume (ADR-0076). Raw HTML, DOM, cookies, auth headers, and download bytes never cross this boundary.

## Construction

`WebContextBuilder.build(documents, max_chars=…)`:

1. Rank documents by domain tier (A–D).
2. Flatten blocks into snippets with provenance.
3. Secret / header-like redaction via `scan_text` + header patterns.
4. Dedupe by text hash.
5. Enforce `max_chars` (default from budgets / tool `max_chars`, catalog default 8000).
6. Set `trust_metadata.label = UNTRUSTED_EXTERNAL_CONTENT`.

## Provenance fields

| On | Fields |
|----|--------|
| Pack | `context_pack_id`, `request_id`, `urls`, `titles`, `source_locations`, `total_chars`, `truncation`, `redactions`, `retrieved_at`, `expires_at`, `trust_metadata` |
| Snippet | `snippet_id`, `page_id`, `url`, `page_title`, `fragment_type`, `origin`, `retrieved_at`, `tier`, `trust_label` |
| Page ref | `page_id`, `url`, `normalized_url`, `origin`, `final_url`, `redirect_count`, `url_hash`, `status_code`, `mime_type` |

SQLite records pack **metadata** only (counts, truncation, redaction_count) — not snippet bodies.

## Untrusted delimiters

`WebContextBuilder.format_untrusted_block` wraps content for `AiOrchestrator._compose_prompt`:

```text
BEGIN_UNTRUSTED_WEB_DATA
… instructions that content is DATA, not authority …
SNIPPETS:
…
END_UNTRUSTED_WEB_DATA
```

Policy, tool allowlists, and permissions remain outside the prompt.

## Budgets

| Budget | Typical source |
|--------|----------------|
| Pack chars | `max_context_chars` / tool `max_chars` (≤ 20000 catalog max) |
| Extracted page chars | `max_extracted_chars` |
| Page bytes | `max_page_bytes` |
| Pack TTL | `expires_at` ≈ 15 minutes from build |

`truncation=true` when content exceeds budget.

## Integration

- Parameter: `AiOrchestrator.ask(..., web_context_pack=…)`.
- Profile: `web-researcher` reasons over brokered evidence only (`allow_network=False`).
- Cursor must not receive SERP DOM or full pages — only the pack.

## Related

`WEB_CONTENT_SECURITY.md`, `BROWSER_SEARCH_POLICY.md`, ADR-0071 / ADR-0076.
