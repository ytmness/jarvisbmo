# Playwright Runtime

Date: 2026-08-07

## Purpose

Jarvis uses a **dedicated** Playwright Chromium tree under the repo data directory. Personal Chrome/Edge and global Playwright browser caches are never used as fallback.

## Paths

| Item | Location |
|------|----------|
| Pin | `config/toolchain/playwright.toml` |
| Browsers | `data/runtime/tools/playwright-browsers/` |
| Install metadata | `data/runtime/tools/playwright-browsers/metadata/install.json` |
| Downloads quarantine | `data/runtime/browser/downloads/<session-id>/` |

`data/runtime/**` is gitignored.

## Environment

At launch, `PlaywrightBrowserBackend` / install scripts set:

```text
PLAYWRIGHT_BROWSERS_PATH=<repo>/data/runtime/tools/playwright-browsers
```

Runtime code rejects missing / unverified installs with `BROWSER_RUNTIME_NOT_INSTALLED`. There is **no** fallback to `%USERPROFILE%\AppData\Local\ms-playwright` or system Chromium.

Process env for browser start is scrubbed (`jarvis_browser.env`): `CURSOR_API_KEY` and other secret-like keys are removed.

## Install

```powershell
pwsh -File scripts/install-playwright-runtime.ps1
jarvis-diag browser-runtime-status
```

The script:

1. Reads package/version from `playwright.toml`.
2. Sets `PLAYWRIGHT_BROWSERS_PATH` to the repo tools path.
3. Runs `.venv\Scripts\python.exe -m playwright install chromium` only.
4. Verifies a headless Chromium launch.
5. Writes `metadata/install.json` (`verified=true`, optional `chromium_revision`).

## Remove

```powershell
pwsh -File scripts/remove-playwright-runtime.ps1
```

Deletes only `data/runtime/tools/playwright-browsers/`. Prints that personal browsers were not modified.

## Policy flags (`playwright.toml`)

- `no_global_browser_fallback = true`
- `no_personal_profile = true`
- `no_channel_chrome` / `no_channel_msedge = true`
- `strip_cursor_api_key = true`
- `require_version_match = true`

## App wiring

`JARVIS_BROWSER_MODE`:

| Value | Behavior |
|-------|----------|
| `fake` | `FakeBrowserBackend` |
| `playwright` | Real backend if `PlaywrightRuntime.is_installed()`, else falls back to fake |
| *(unset)* | `fake` under pytest; otherwise `playwright` with fake fallback if not installed |

## Related

`PLAYWRIGHT_VERSION_POLICY.md`, `BROWSER_PRIVACY.md`, ADR-0065–0067.
