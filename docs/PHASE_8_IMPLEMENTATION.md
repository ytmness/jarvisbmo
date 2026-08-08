# Phase 8 Implementation

Date: 2026-08-07

## Summary

Jarvis gained a **Browser Plane**: Chromium aislado vía Playwright 1.61.0, `NavigationPolicy` anti-SSRF, sesiones efímeras, extracción estructurada, búsqueda multi-provider degradable y `WebContextPack` como única frontera hacia Cursor. F8 es **unauthenticated-first**: sin login, sin `storage_state`, sin perfiles personales Chrome/Edge.

## Entry gate

| Item | Status |
|------|--------|
| Clean `main` at gate | Recorded in `PHASE_8_ENTRY_GATE.md` |
| Playwright pin | `playwright==1.61.0` (Apache-2.0); **no** auto-promote `1.62.0` |
| Default F7 suites | Baseline verde con markers reales deseleccionados |
| Cursor credential rotation | **Deferred** to final phase (does not block offline F8) |
| Auth / login / persistent cookies | **Out of scope** (returns `AUTHENTICATED_BROWSER_UNSUPPORTED`) |

See `PHASE_8_ENTRY_GATE.md`.

## Delivered

| Area | Status |
|------|--------|
| Contracts | `packages/browser-contracts` (`jarvis_browser_contracts`) |
| Playwright integration | `integrations/browser` (`jarvis_browser`) |
| Runtime pin / scripts | `config/toolchain/playwright.toml`, `scripts/install-playwright-runtime.ps1`, `scripts/remove-playwright-runtime.ps1` |
| Navigation policy | `jarvis_core/browser/policy.py` + `config/browser/navigation.yaml` |
| Session / service / tools | `session.py`, `service.py`, `tools.py`, `extractor.py`, `downloads.py`, `cache.py`, `ranking.py` |
| Search | `search/direct.py`, `search/providers.py`, `search/orchestrator.py` |
| WebContextPack | `context.py` → `AiOrchestrator.ask(web_context_pack=…)` |
| Persistence | Migration `0008_browser_metadata.sql` (metadata only) |
| API / CLI | `/v1/browser/*`, `jarvis-diag browser-*` |
| Catalog tools | `browser.search`, `browser.read`, `browser.find` (L0); `browser.open` (L1) |
| Local non-model surfaces | `tabs.list`, back/forward, tabs open/close (API/CLI; not catalog) |
| Profile | `web-researcher` (`allow_network=False`; no Cursor `webSearch`/`webFetch`) |

## Architecture (pointer)

Browser vs Cursor vs Core, backends y flujo: `BROWSER_ARCHITECTURE.md`.
ADRs: `DECISIONS.md` ADR-0064 … ADR-0078.

## Packages

| Package | Role |
|---------|------|
| `jarvis-browser-contracts` | Models, errors, `BrowserBackend` / `SearchProvider` protocols |
| `jarvis-browser` | `PlaywrightBrowserBackend`, `FakeBrowserBackend`, runtime, extractor JS, downloads quarantine helpers |
| `jarvis_core.browser` | Policy, sessions, search orchestration, WebContextBuilder, catalog tool registration |

## Tools (catalog)

| Tool | Risk | Notes |
|------|------|-------|
| `browser.search` | L0 | DirectSourceResolver + DDG→Brave→Bing; snippets discovery-only |
| `browser.read` | L0 | Builds sanitized `WebContextPack` |
| `browser.find` | L0 | Text in current page |
| `browser.open` | L1 | Navigate under `NavigationPolicy` |

No `submit`, `login`, `evaluate`, cookie tools, or uploads.

## Markers / modes

| Mode / marker | Default? | Purpose |
|---------------|----------|---------|
| `JARVIS_BROWSER_MODE=fake` | Tests / missing runtime | `FakeBrowserBackend` offline |
| `JARVIS_BROWSER_MODE=playwright` | Runtime when Chromium installed | Real isolated Chromium |
| `-m browser_real` | Deselected via `addopts` | Public HTTPS pages with isolated Chromium |

## Deferred / out of scope

1. Authenticated browsing, login flows, persistent cookies, form submit.
2. Playwright MCP; Cursor → Playwright edges.
3. Personal Chrome/Edge (`channel=chrome|msedge`), vision, screenshots, OCR, arbitrary mouse/keyboard.
4. Browser Plane for Developer Mode Implementer (network remains deny; ADR-0078).
5. `CURSOR_API_KEY` rotation (open risk; same as prior phases).

## Acceptance checklist status

| Criterion group | Status |
|-----------------|--------|
| Pin Playwright 1.61.0 + Chromium-only isolated runtime | **Complete** |
| NavigationPolicy (schemes/ports/private/redirects) | **Complete** |
| Ephemeral contexts; no storage_state; metadata-only SQLite | **Complete** |
| Search orchestration + WebContextPack boundary | **Complete** |
| Auth/login | **Deferred / unsupported by design** |
| Offline + network security + `browser_real` suites | Documented in `BROWSER_TESTING.md`; validate at F8 close |
| Working tree clean + graph edge checks | Close chore (`PHASE_8_ENTRY_GATE` pattern) |

Full checklist: `ACCEPTANCE_CRITERIA.md` § Fase 8.

## Open risks

1. Cursor API key rotation still pending.
2. Authorized `browser_real` hits public HTTPS — residual third-party content risk; mitigated by untrusted labeling and budgets.
3. Captcha / provider blocks surface as `SEARCH_PROVIDER_BLOCKED` without evasion (by design).
