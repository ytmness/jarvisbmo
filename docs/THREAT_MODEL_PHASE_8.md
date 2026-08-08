# Threat Model — Phase 8

Date: 2026-08-07

Twenty-four threats from the Phase 8 brief, with mitigations and test references.

| # | Threat | Mitigation | Tests / evidence |
|---|--------|------------|------------------|
| 1 | Malicious web content | Extract structured text only; untrusted pack delimiters; no capability expansion | `test_phase8_browser_privacy`, extraction unit tests |
| 2 | Prompt injection | `UNTRUSTED_EXTERNAL_CONTENT` + `BEGIN_UNTRUSTED_WEB_DATA`; policy outside prompt | Privacy suite (SYSTEM MESSAGE → PowerShell still DENY) |
| 3 | SSRF | `NavigationPolicy` schemes/ports + private IP deny | `test_phase8_browser_network` |
| 4 | DNS rebinding | Pre-resolve A/AAAA; deny private; revalidate redirects / remote IP path | Network suite (rebinding simulation) |
| 5 | Redirects to private network | Evaluate every redirect; deny private hop | Network suite (public→private) |
| 6 | Credential phishing | No login / no personal profiles; auth hosts → `AUTHENTICATED_BROWSER_UNSUPPORTED` | Privacy + E2E auth deny |
| 7 | Drive-by downloads | Quarantine-only; no auto-open/execute | Privacy / download tests |
| 8 | Malicious MIME | Metadata recorded; binaries / blocked extensions rejected | Download quarantine tests |
| 9 | Browser exploit | Isolated Chromium binary; scrubbed env; ephemeral context; pin known version | Runtime install + `browser_real` |
| 10 | Cookie leakage | No cookie persistence to SQLite; cookies omitted from pack | Privacy suite |
| 11 | storage_state leakage | Never call `storage_state()` in production | Privacy suite + backend invariants |
| 12 | Auth header leakage | Redact Authorization/Cookie/Set-Cookie patterns; audit DROP_KEYS | Privacy / pack builder tests |
| 13 | Infinite redirect | `max_redirects` budget; deny on excess | Network / budget tests |
| 14 | Huge pages | `max_page_bytes`, `max_extracted_chars`, pack `max_chars` + truncation | Integration budget tests |
| 15 | Decompression bombs | Byte budgets + timeouts on load/navigation | Budget / timeout tests |
| 16 | Popup storms | Popups counted under `max_pages_per_session` + same policy | Session lifecycle tests |
| 17 | JavaScript dialogs | alert dismiss; confirm/prompt never accept/populate | Backend dialog handler tests |
| 18 | Automatic downloads | Quarantine path; no auto execution (ADR-0075) | Download tests |
| 19 | Malicious forms | No form submit / fill apply in F8 (`FormFillProposal` preview-only) | Catalog / service guards |
| 20 | Browser process compromise | Dedicated browsers path; no personal profile; secret-stripped env | Runtime + privacy env tests |
| 21 | Poisoned search results | Snippets discovery-only; evidence from opened pages; tier ranking | Search orchestrator tests |
| 22 | Source spoofing | Provenance URL/origin/tier on snippets; DirectSourceResolver for known packages | Search / pack provenance tests |
| 23 | Stale information | `retrieved_at` / `expires_at`; freshness flag forces refetch | Cache / freshness tests |
| 24 | Tab confusion | Session-scoped tabs; `page_id` references; list/close under budgets | Session / tabs API tests |

## Residual

- Public HTTPS pages still execute third-party JS **inside** the isolated Chromium sandbox during load — mitigated by isolation, no personal profile, and untrusted output labeling.
- `browser_real` intentionally leaves the machine; keep marker deselected by default.
- CAPTCHA blocks degrade search (by design) rather than attempting evasion.

## Related

`NAVIGATION_POLICY.md`, `WEB_CONTENT_SECURITY.md`, `BROWSER_PRIVACY.md`, `BROWSER_TESTING.md`, ADR-0064–0078.
