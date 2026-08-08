# Playwright Version Policy

Date: 2026-08-07

## Pin (Phase 8)

| Field | Value |
|-------|-------|
| Package | `playwright` |
| Version | **1.61.0** |
| License | Apache-2.0 |
| Requires-Python (upstream) | `>=3.10` |
| Browsers installed | **chromium only** |
| Published (PyPI, gate record) | 2026-06-29 |
| Latest observed (not promoted) | `1.62.0` |

Sources of truth:

- `config/toolchain/playwright.toml` → `version = "1.61.0"`, `browsers = ["chromium"]`
- `integrations/browser/pyproject.toml` → `playwright==1.61.0`
- `EXPECTED_PLAYWRIGHT_VERSION` in `jarvis_browser.runtime`

Jarvis workspace packages target Python `>=3.12`; the upstream Playwright marker remains `>=3.10`.

## Forbidden practices

- Do **not** pin or install `latest`.
- Do **not** auto-promote to `1.62.0` (or any newer) solely because it is newest on PyPI.
- Do **not** install Firefox or WebKit in F8.
- Do **not** use `channel="chrome"` / `channel="msedge"`.

Same exposure policy as Graphify: keep a known-good pin unless a concrete fix plus full matrix justifies an ADR promotion.

## Install source / runtime path

| Item | Value |
|------|-------|
| Install source | `python -m playwright install chromium` with isolated `PLAYWRIGHT_BROWSERS_PATH` |
| Runtime path | `data/runtime/tools/playwright-browsers/` |
| Chromium revision | Recorded in `metadata/install.json` when detectible at install time |

## Upgrade process

1. Open ADR amending Playwright version (new decision after ADR-0064).
2. Update `playwright.toml`, `jarvis-browser` dependency, and `EXPECTED_PLAYWRIGHT_VERSION`.
3. Re-run `scripts/install-playwright-runtime.ps1` (fresh browsers tree recommended).
4. Run offline suite + `browser_real` + network security suite.
5. Document Chromium revision and any API/behavior deltas in this file.

## Rollback

1. Revert pin files to `1.61.0`.
2. `scripts/remove-playwright-runtime.ps1` then reinstall at the rolled-back pin.
3. Confirm `PlaywrightRuntime.verify()` and `jarvis-diag browser-runtime-status`.

## Rejection: auto-promote 1.62.0

`1.62.0` was observed as latest at F8 entry and is **explicitly not pinned**. Promotion requires:

- A specific bug/security need for Jarvis Browser Plane.
- Compatibility check with Chromium-only install and F8 security tests.
- A written ADR. Pass-by: “it is latest” is insufficient.

## Related

`PHASE_8_ENTRY_GATE.md`, `PLAYWRIGHT_RUNTIME.md`, ADR-0064–0066.
