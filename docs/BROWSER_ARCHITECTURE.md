# Browser Architecture

Date: 2026-08-07

## Purpose

Describe the Jarvis **Browser Plane**: an isolated Chromium controlled only by Playwright, with Python Core owning policy, sessions, and the `WebContextPack` boundary toward Cursor.

## Planes

| Plane | Control surface | Relationship |
|-------|-----------------|--------------|
| Browser Plane | Playwright → dedicated Chromium | This document |
| Windows Plane | UIA / processes / volume | **Separate** — never drives Chromium via UI Automation (ADR-0077) |
| Developer Mode | Worktrees / patches | Browser tools **not** on Implementer; F7 network stays deny (ADR-0078) |
| Cursor | Reasoning only | Receives `WebContextPack` text; never imports Playwright |

## Component flow

```mermaid
flowchart TD
  User[Usuario / voz / CLI / API] --> Core[jarvis-core]
  Core --> Broker[ToolBroker + PolicyEngine]
  Broker --> BS[BrowserService]
  BS --> Pol[NavigationPolicy]
  BS --> Sess[BrowserSessionManager]
  BS --> Search[SearchOrchestrator]
  BS --> Ctx[WebContextBuilder]
  Sess --> Backend[BrowserBackend]
  Search --> Backend
  Backend -->|fake| Fake[FakeBrowserBackend]
  Backend -->|playwright| PW[PlaywrightBrowserBackend]
  PW --> Runtime[PlaywrightRuntime Chromium aislado]
  Ctx --> Pack[WebContextPack]
  Pack --> Orch[AiOrchestrator]
  Orch --> Cursor[Cursor adapter / web-researcher]
```

Hard invariants:

- No Cursor → Playwright edge.
- No API path that launches Playwright without going through `BrowserService` + policy.
- Only `PlaywrightBrowserBackend` imports `playwright.async_api`.

## Session model

| Field | Default / rule |
|-------|----------------|
| Mode | `ephemeral` (`BrowserSessionMode.EPHEMERAL`) |
| Lifetime | Soft expiry (~30 min on session model) |
| Pages / navigations | Budgets from `config/browser/navigation.yaml` |
| Context | New Playwright `BrowserContext` per operation; closed when done |
| Persistence | SQLite metadata only (`0008_browser_metadata.sql`) — no HTML, cookies, storage_state, or form values |

One active browser session is managed per Jarvis session coordination path; tools accept optional `session_id`.

## Backends

| Backend | When | Notes |
|---------|------|-------|
| `FakeBrowserBackend` | `JARVIS_BROWSER_MODE=fake`, pytest, or missing Chromium install | In-memory pages / fixture HTML; respects policy callback |
| `PlaywrightBrowserBackend` | `JARVIS_BROWSER_MODE=playwright` and runtime verified | Headless Chromium under `PLAYWRIGHT_BROWSERS_PATH` |

Selection lives in `AppContext._build_browser` (`services/jarvis-core`).

## Extraction and search

```mermaid
flowchart LR
  Q[Query] --> D[DirectSourceResolver]
  D -->|hit| Nav[navigate authoritative URLs]
  D -->|miss| P1[duckduckgo_html]
  P1 -->|blocked| P2[brave_web]
  P2 -->|blocked| P3[bing_web]
  Nav --> Ext[WebDocumentExtractor]
  P1 --> Open[Open ranked pages]
  Open --> Ext
  Ext --> Pack[WebContextPack]
```

Snippets from SERPs are discovery-only. Evidence in the pack comes from opened pages after extraction, secret scan, ranking, and char budget.

## Surfaces

| Surface | Examples |
|---------|----------|
| Catalog tools | `browser.search`, `browser.read`, `browser.find`, `browser.open` |
| HTTP | `GET /v1/browser/status`, `…/runtime`, sessions CRUD, navigate/search/read/find/tabs/links |
| CLI | `browser-status`, `browser-runtime-status`, `browser-open`, `browser-search`, `browser-read`, `browser-find`, `browser-links`, `browser-close` |

API rejects arbitrary keys such as `channel`, `user_data_dir`, `js`, `headers`, `proxy`, `storage_state`, `executable_path`.

## See also

`PLAYWRIGHT_RUNTIME.md`, `NAVIGATION_POLICY.md`, `WEB_CONTEXT_PACK.md`, `BROWSER_SEARCH_POLICY.md`, `PHASE_8_IMPLEMENTATION.md`, ADR-0064–0078.
