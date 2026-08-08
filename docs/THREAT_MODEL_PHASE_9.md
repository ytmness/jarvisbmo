# Threat Model — Phase 9

Date: 2026-08-08

Eighteen threats from the Phase 9 brief, with mitigations and test references.

| # | Threat | Mitigation | Tests / evidence |
|---|--------|------------|------------------|
| 1 | Visual prompt injection | `UNTRUSTED_VISUAL_CONTENT` + `BEGIN_UNTRUSTED_VISUAL_DATA`; policy outside prompt | `test_phase9_vision_privacy::test_visual_prompt_injection_does_not_expand_permissions` |
| 2 | Injection triggers tool expansion | Broker allowlist unchanged; no new tools from vision path | Same + registry invariant |
| 3 | Injection opens apps / PowerShell | Perception ≠ action; no side-effect tools | `test_injection_does_not_open_powershell`, E2E injection suites |
| 4 | Sensitive window capture (login/UAC) | Process/title deny list + `SENSITIVE_WINDOW_DENIED` | `test_sensitive_window_denied`, `test_phase9_capture_policy` |
| 5 | Password manager windows | Token match on process name | `test_password_manager_process_denied` |
| 6 | Elevated target capture | Integrity check → `ELEVATED_TARGET_DENIED` | `test_elevated_target_denies_capture_for_low_integrity_jarvis` |
| 7 | AI release without verified capability | Default `UNKNOWN`; only `VERIFIED_SUPPORTED` gates release | `test_ai_release_blocked_when_capability_unknown`, `test_phase9_capabilities` |
| 8 | Model name heuristics bypass | No inference from name; probe-only VERIFIED | `test_assumed_does_not_equal_verified_supported` |
| 9 | Pixel persistence in SQLite | Metadata-only migration 0009; dispose clears bytes | `test_sqlite_metadata_has_no_image_bytes`, `assert_no_png_in_sqlite` |
| 10 | Historical PNG retrieval | No `/image` or PNG API routes | `test_no_png_image_endpoint` |
| 11 | Coordinate / click via vision schema | `_BANNED_KEYS` on tool/API args | `test_vision_tool_catalog`, static schema guards |
| 12 | Full desktop / monitor capture | Window-scoped capture only; no BitBlt desktop | Backend contracts + resolver modes |
| 13 | Continuous desktop streaming | Snapshot-only; rate budget `max_frequency_hz` | `test_rate_and_size_limits` |
| 14 | OCR microservice exfiltration | No OCR service; UIA-first structural path | UIA sufficient path tests |
| 15 | TOCTOU window swap | HWND/PID revalidate before capture | `test_capture_target_changed_on_revalidate` |
| 16 | Sensitive UIA leaked to model | `allow_capture` without `allow_ai_release` when sensitive controls | `test_allow_capture_without_ai_release_on_sensitive_uia` |
| 17 | Mid-capture backend fallback | Backend fixed at resolver build; provenance records actual backend | Resolver unit tests; `wgc_real` vs `vision_real` |
| 18 | Alternate vision API / Computer Use | Cursor sole visual AI; no Computer Use tools | Catalog grep + ADR-0086; Developer Mode no vision |

## Residual

- Degraded PrintWindow may miss layered/DWM content — mitigated by `degraded=true` in provenance and preferring WGC when available.
- Real capture tests intentionally touch the desktop — keep `vision_real` / `wgc_real` deselected by default.
- Until `cursor_vision_capability_real` runs, all models remain `UNKNOWN` for release — by design.
- Public-window pixels may briefly exist in memory during inspect — mitigated by dispose + no SQLite PNG.

## Related

[VISION_PRIVACY.md](VISION_PRIVACY.md), [SCREEN_CAPTURE_POLICY.md](SCREEN_CAPTURE_POLICY.md), [VISION_TESTING.md](VISION_TESTING.md), ADR-0079–0092.
