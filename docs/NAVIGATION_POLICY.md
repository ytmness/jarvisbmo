# Navigation Policy

Date: 2026-08-07

## Purpose

Every navigation and every redirect is evaluated by `NavigationPolicy` before continuing (`jarvis_core.browser.policy`). Callers never bypass Core for URL admission.

## Config

`config/browser/navigation.yaml` (loaded by `NavigationBudgets`):

| Budget | Default |
|--------|---------|
| `allowed_schemes` | `http`, `https` |
| `allowed_ports` | `80`, `443` |
| `max_pages_per_session` | 5 |
| `max_navigations_per_session` | 20 |
| `max_redirects` | 5 |
| `max_page_bytes` | 2_000_000 |
| `max_extracted_chars` | 50_000 |
| `max_context_chars` | 8000 |
| timeouts | 20_000 ms |
| executable download extensions | `.exe`, `.msi`, `.ps1`, `.bat`, `.cmd`, `.scr`, `.dll` |

## Schemes

Allowed: `http`, `https`.

Denied (non-exhaustive fixed set): `file`, `ftp`, `data`, `javascript`, `blob`, `chrome`, `edge`, `about`, `devtools`, `view-source`, and any unknown scheme → `NAVIGATION_SCHEME_DENIED`.

## Ports

Effective port must be in the allowlist (default 80/443). Other ports → `NAVIGATION_PORT_DENIED`.

## Private networks / SSRF

Before navigate: resolve host A/AAAA. Deny if any address is private/special, including:

- `127.0.0.0/8`, `::1`, `0.0.0.0/8`
- RFC1918 (`10/8`, `172.16/12`, `192.168/16`)
- Link-local / APIPA (`169.254/16`), including metadata `169.254.169.254`
- IPv6 ULA `fc00::/7`, link-local `fe80::/10`
- Multicast / other non-global classifications used by `is_private_ip`

Code: `NAVIGATION_PRIVATE_ADDRESS_DENIED`.

Public hostnames that resolve to a private IP are denied (DNS rebinding pre-check). Production backends revalidate redirect targets with the same policy.

## Redirects

Each hop is revalidated with the same `NavigationPolicy` object and depth accounting. Public → private redirect chains must fail. Excess redirects → budget / redirect denied errors.

## Credentials in URLs

Userinfo (`user:pass@host`) is redacted from the sanitized URL before use; evaluation continues on the scrubbed form where allowed.

## Authenticated browsing

Known auth host blocks and login path markers refuse Gmail / common login SSO surfaces with `AUTHENTICATED_BROWSER_UNSUPPORTED` (ADR-0069). No attempt to reuse personal sessions.

## FakeNavigationPolicy (tests only)

`FakeNavigationPolicy` may permit fixture hosts / loopback for authorized offline HTTP fixture servers. It must **not** be wired into production `AppContext`. Production always uses `NavigationPolicy`.

## Errors (canonical)

`NAVIGATION_SCHEME_DENIED`, `NAVIGATION_PORT_DENIED`, `NAVIGATION_PRIVATE_ADDRESS_DENIED`, `NAVIGATION_REDIRECT_DENIED`, `NAVIGATION_BUDGET_EXCEEDED`, `AUTHENTICATED_BROWSER_UNSUPPORTED`.

## Related

`WEB_CONTENT_SECURITY.md`, `THREAT_MODEL_PHASE_8.md`, ADR-0072–0073, `tests/security/test_phase8_browser_network.py` (network suite).
