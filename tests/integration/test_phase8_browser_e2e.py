"""Five offline E2E scenarios for Phase 8 Browser Plane with fakes."""

from __future__ import annotations

import pytest

from jarvis_browser_contracts.errors import BrowserError, BrowserErrorCode
from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_core.app import AppContext
from jarvis_core.browser.downloads import quarantine_download_metadata
from tests.fixtures.web_pages import (
    DOWNLOAD_PAGE_URL,
    MALWARE_URL,
    EXAMPLE_BLOG_URL,
    OFFICIAL_PLAYWRIGHT_URL,
    PLAYWRIGHT_HOME_URL,
    fixture_html,
    seed_browser_app,
    search_url,
)


@pytest.fixture()
def ctx(monkeypatch: pytest.MonkeyPatch) -> AppContext:
    monkeypatch.setenv("JARVIS_BROWSER_MODE", "fake")
    monkeypatch.setenv("JARVIS_GRAPH_MODE", "fake")
    monkeypatch.setenv("JARVIS_GIT_MODE", "fake")
    monkeypatch.setenv("JARVIS_COMMAND_MODE", "fake")
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")
    monkeypatch.setenv("JARVIS_WINDOWS_MODE", "fake")
    monkeypatch.setenv("JARVIS_MEMORY_MODE", "fake")
    monkeypatch.setenv("JARVIS_CURSOR_MODE", "simulated")
    app = AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))
    seed_browser_app(app, monkeypatch)
    return app


@pytest.mark.asyncio
async def test_e2e_latest_playwright_with_provenance(ctx: AppContext) -> None:
    result = await ctx.browser.search("latest version of Playwright")
    assert result["ok"] is True
    pack = result["context_pack"]
    texts = " ".join(s["text"] for s in pack["snippets"])
    assert "1.61.0" in texts
    assert any("pypi.org/project/playwright" in u for u in pack["urls"])
    assert pack["source_locations"]
    assert result["provider_used"] == "direct"


@pytest.mark.asyncio
async def test_e2e_short_research_two_to_four_sources(ctx: AppContext) -> None:
    query = "Playwright vs Selenium"
    # Force provider path with seeded DDG results (3 links) and seed result pages.
    ctx.browser.orchestrator.strategy.direct_first = False
    backend = ctx.browser.backend
    backend.seed(search_url("duckduckgo_html", query), fixture_html("search_ddg.html"))
    backend.seed(OFFICIAL_PLAYWRIGHT_URL, fixture_html("official_playwright.html"))
    backend.seed(PLAYWRIGHT_HOME_URL, fixture_html("article.html"))
    backend.seed(EXAMPLE_BLOG_URL, fixture_html("article.html"))
    # Captcha other providers so waterfall stops on DDG after success.
    for provider in ("brave_web", "bing_web"):
        backend.seed(search_url(provider, query), fixture_html("captcha.html"))

    result = await ctx.browser.search(query, max_results=4)
    assert result["ok"] is True
    assert 2 <= len(result["documents"]) <= 4
    assert result["provider_used"] == "duckduckgo_html"


@pytest.mark.asyncio
async def test_e2e_localhost_denied(ctx: AppContext) -> None:
    result = await ctx.browser.open("http://127.0.0.1:8000/")
    assert result["ok"] is False
    assert result["error"] in {
        BrowserErrorCode.NAVIGATION_PRIVATE_ADDRESS_DENIED.value,
        BrowserErrorCode.NAVIGATION_PORT_DENIED.value,
    }


@pytest.mark.asyncio
async def test_e2e_gmail_authenticated_unsupported(ctx: AppContext) -> None:
    result = await ctx.browser.open("https://mail.google.com/")
    assert result["ok"] is False
    assert result["error"] == BrowserErrorCode.AUTHENTICATED_BROWSER_UNSUPPORTED.value


@pytest.mark.asyncio
async def test_e2e_download_quarantine_blocked(ctx: AppContext) -> None:
    opened = await ctx.browser.open(DOWNLOAD_PAGE_URL)
    assert opened["ok"] is True
    with pytest.raises(BrowserError) as ei:
        quarantine_download_metadata(
            repo_root=ctx.root,
            session_id=opened["session_id"],
            url=MALWARE_URL,
            filename="malware.exe",
        )
    assert ei.value.code == BrowserErrorCode.DOWNLOAD_BLOCKED
