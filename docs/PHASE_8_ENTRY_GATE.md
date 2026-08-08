# Phase 8 Entry Gate

**Status:** Closed for implementation start
**Date:** 2026-08-07
**Branch:** `main` @ `98d1620`

## Preconditions verified

| Check | Result |
|-------|--------|
| `git status` clean on `main` | Pass |
| Default F7 suites (`pytest` with current addopts) | 176 passed, 10 deselected |
| `cursor_developer_real` deselected | Pass (excluded via addopts) |
| No real Cursor in default tests | Pass |
| Graphify runtime isolated | `graphify 0.9.34` |
| Playwright in `.venv` before F8 | Not installed (expected) |

## Playwright pin (F8)

| Field | Value |
|-------|-------|
| Package | `playwright` |
| Version | `1.61.0` |
| License | Apache-2.0 |
| Requires-Python | `>=3.10` |
| Published (PyPI) | 2026-06-29 |
| Latest observed (not promoted) | `1.62.0` |

**Promotion rule:** Do not pin `1.62.0` solely because it is latest. Same exposure policy as Graphify: keep a known-good pin for the phase unless a concrete fix plus full matrix justifies promotion via ADR.

## Deferred risks (do not block offline F8)

- `CURSOR_API_KEY` rotation remains deferred until the final phase. Real Cursor markers (`cursor_real`, `cursor_developer_real`) stay deselected.
- Offline/fake browser tests and isolated Chromium `browser_real` against public HTTPS pages do **not** require credential rotation.

## Hard boundaries preserved

- Browser Plane must not introduce Cursor → Playwright edges.
- Developer Mode remains separate; Implementer network policy stays `deny`.
- No Selenium, Puppeteer, Playwright MCP, personal Chrome/Edge profiles, or authenticated browsing in F8.
