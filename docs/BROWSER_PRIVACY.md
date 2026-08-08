# Browser Privacy

Date: 2026-08-07

## Ephemeral by default

Default session mode is `ephemeral`. Each Playwright operation uses an isolated `BrowserContext` that is closed when the operation finishes (ADR-0068). Permissions start empty (camera, mic, geolocation, notifications, clipboard, MIDI, Bluetooth, filesystem denied at context policy).

## No personal profiles

Forbidden (ADR-0067):

- `channel="chrome"` / `channel="msedge"`
- User Data directories of the signed-in Chrome/Edge
- Password managers / user extensions from the personal install

Binaries come only from the isolated Playwright path (`PLAYWRIGHT_RUNTIME.md`).

## No storage_state

Production backends must not call `context.storage_state()`. Persistence of auth cookies/localStorage for reuse is disabled (ADR-0070). Temporary vault/fixtures are test-only if ever used.

## SQLite / audit

Migration `0008_browser_metadata.sql` stores:

- Session counters and status
- Navigation `url_hash`, origin/domain, status, durations, deny codes
- Pack counts / truncation / redaction counts
- Download metadata (name, mime, size, sha256, block flags)

**Never** stored: HTML, DOM, cookies, `storage_state`, screenshots, download bytes, form field values.

## Cookies toward Cursor

Cookies are not included in `WebContextPack`. Search provider results expose only title/url/snippet/rank/provider.

## Downloads quarantine

Path: `data/runtime/browser/downloads/<session-id>/`.

- Executable extensions blocked (see navigation.yaml)
- Never open / execute / extract / copy into project automatically
- Bytes never forwarded to Cursor (ADR-0075)

## Process secrets

Browser launch env strips `CURSOR_API_KEY` and other secret-like variables (`jarvis_browser.env.scrub_process_env_secrets` / `build_minimal_browser_env`).

## Dialogs

| Dialog | Behavior |
|--------|----------|
| alert | dismiss + log |
| confirm | never auto-accept (dismiss) |
| prompt | never populate (dismiss) |

## Related

`PLAYWRIGHT_RUNTIME.md`, `WEB_CONTENT_SECURITY.md`, ADR-0067–0070, `tests/security/test_phase8_browser_privacy.py`.
