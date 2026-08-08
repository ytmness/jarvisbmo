# Browser Testing

Date: 2026-08-07

## Markers

Declared in root `pyproject.toml`:

| Marker | Default collection | Purpose |
|--------|--------------------|---------|
| `browser_real` | **Deselected** via `addopts` | Isolated Playwright Chromium against public HTTPS |
| *(none)* | Included | Offline FakeBrowserBackend + policy/security tests |

Same pattern as `graphify_real` / `developer_real` / `cursor_real`.

## Modes

```powershell
$env:JARVIS_BROWSER_MODE = "fake"        # default under pytest
# $env:JARVIS_BROWSER_MODE = "playwright"  # requires install-playwright-runtime.ps1
```

Default suites must remain **offline**: no live network, no personal browser.

## Fixtures

Expected layout (security / integration suites):

| Path | Role |
|------|------|
| `tests/fixtures/web/*.html` | Static pages (article, prompt injection, secrets, etc.) |
| Authorized HTTP fixture server | Opt-in for redirect / local policy tests with `FakeNavigationPolicy` |

Production code paths must keep using `NavigationPolicy`, not the fake.

## Suites

| Suite | Path (canonical) | Network? |
|-------|------------------|----------|
| Unit / contracts | `tests/unit/test_phase8_*`, `tests/contracts/*browser*` | No |
| Integration offline | `tests/integration/test_phase8_*` | No (`FakeBrowserBackend`) |
| Network security | `tests/security/test_phase8_browser_network.py` | No (simulated destinations) |
| Privacy / content | `tests/security/test_phase8_browser_privacy.py` | No |
| Voice E2E offline | browser + simulated Cursor + TTS fixtures | No |
| Real Chromium | `tests/browser_real/` + `-m browser_real` | Yes (public HTTPS only) |

## browser_real rules

1. Install runtime: `pwsh -File scripts/install-playwright-runtime.ps1`.
2. Run explicitly: `pytest -m browser_real`.
3. Only stable public HTTPS URLs; no private nets, no auth walls, no personal accounts.
4. Document run: Playwright version, Chromium revision/path, URLs, nav counts, cleanup, absence of cookies/`storage_state`.
5. Never enable for default CI collection while deselected in `addopts`.

## Network security coverage (offline)

Cases include: localhost / `127.0.0.1`, RFC1918, private IPv6, denied ports, public→private redirect, rebinding simulation, `file:` / `javascript:` / `data:`, credentials in URL.

## Privacy coverage (offline)

Personal profile never opened; `storage_state` never written; cookies absent from SQLite/logs/pack; Authorization redacted; `CURSOR_API_KEY` absent from browser env; quarantined executable not run; prompt-injection fixture remains untrusted data.

## Related

`PHASE_8_IMPLEMENTATION.md`, `NAVIGATION_POLICY.md`, `PLAYWRIGHT_RUNTIME.md`.


## browser_real validation (2026-08-08)

| Field | Value |
|-------|-------|
| Playwright | 1.61.0 |
| Chromium revision | 1228 |
| Chromium version | 149.0.7827.55 (Chrome for Testing) |
| Runtime path | data/runtime/tools/playwright-browsers/ (gitignored) |
| URLs visited | https://pypi.org/project/playwright/, https://playwright.dev/ |
| Result | 1 passed |
| Personal Chrome/Edge | untouched |
| storage_state / cookies persisted | no |
| Cleanup | session close + context close |

