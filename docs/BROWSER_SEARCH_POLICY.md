# Browser Search Policy

Date: 2026-08-07

## Goal

Discover public sources safely, then extract evidence from real pages. Cursor never chooses provider URLs, selectors, headers, user-agents, proxies, or page JavaScript.

## Pipeline

1. **DirectSourceResolver** (`direct_first=true`) — map well-known package/doc/repo queries to authoritative HTTPS URLs (`KnowledgeTarget`: package, documentation, company, repository, general_web, unknown).
2. If no direct hit, providers in order:
   - `duckduckgo_html`
   - `brave_web`
   - `bing_web`
3. Open a small set of ranked pages (default `max_pages_to_open=4`) under `NavigationPolicy`.
4. Build `WebContextPack` from extracted documents (not from SERP DOM).

Defaults also include `max_results=8`, `max_provider_attempts=2`, `max_search_queries_per_request=3`, concurrency 1, and a minimum interval between provider calls.

## Provider contract

Each provider returns only: `title`, `url`, `snippet`, `rank`, `provider`. No ads blob, no AI summaries, no tracking-param DOM dump into the pack.

## CAPTCHA / challenge = blocked

Challenge pages mark `SearchProviderHealth` as `BLOCKED` with cooldown, then try the next provider. If all fail → `SEARCH_PROVIDER_BLOCKED`.

**Not allowed:** CAPTCHA solvers, stealth plugins, fingerprint rotation, proxy farms, aggressive retries, or user-agent roulette.

## Snippets are discovery-only

SERP snippets help choose which pages to open. Pack evidence must come from navigated pages after extraction and sanitation. Prefer Tier A domains when ranking.

## Health and cache

`SearchProviderHealthStore` tracks AVAILABLE / DEGRADED / BLOCKED / UNAVAILABLE. Short-TTL page and search caches may reuse results with visible age; `freshness_required` forces refetch when stale.

## Offline / network modes

`FakeBrowserBackend` can simulate provider pages offline. Real providers require network and isolated Chromium (`browser_real` or runtime playwright mode).

## Related

`WEB_CONTEXT_PACK.md`, `TOOL_CATALOG.md` § `browser.search`, ADR-0071 / ADR-0076.
