"""Phase 8 Browser Plane integration tests (offline / FakeBrowserBackend)."""

from __future__ import annotations

import pytest

from jarvis_browser import FakeBrowserBackend
from jarvis_browser_contracts.errors import BrowserErrorCode
from jarvis_browser_contracts.models import WebContextPack
from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_core.ai.orchestrator import AiOrchestrator
from jarvis_core.ai.profiles import DEVELOPER_IMPLEMENTER
from jarvis_core.app import AppContext
from jarvis_core.browser.context import WebContextBuilder
from jarvis_core.browser.policy import NavigationBudgets
from tests.fixtures.web_pages import (
    ARTICLE_URL,
    OFFICIAL_PLAYWRIGHT_URL,
    seed_browser_app,
    seed_captcha_providers,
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
async def test_session_open_read_find_links_tabs_close(ctx: AppContext) -> None:
    created = await ctx.browser.create_session("jses_browser_1")
    assert created["ok"] is True
    sid = created["session"]["session_id"]

    opened = await ctx.browser.open(ARTICLE_URL, session_id=sid)
    assert opened["ok"] is True
    assert opened["document"]["title"]

    read = await ctx.browser.read(sid)
    assert read["ok"] is True
    pack = read["context_pack"]
    assert pack["snippets"]
    assert pack["trust_metadata"]["label"] == "UNTRUSTED_EXTERNAL_CONTENT"

    found = await ctx.browser.find(sid, "Jarvis")
    assert found["ok"] is True
    assert found["count"] >= 1

    links = await ctx.browser.links(sid)
    assert links["ok"] is True
    assert links["links"]

    tabs = await ctx.browser.tabs(sid)
    assert tabs["ok"] is True
    assert tabs["tabs"]

    closed = await ctx.browser.close_session(sid)
    assert closed["ok"] is True
    assert closed["session"]["status"] == "closed"


@pytest.mark.asyncio
async def test_search_playwright_direct_provenance(ctx: AppContext) -> None:
    result = await ctx.browser.search("latest version of Playwright")
    assert result["ok"] is True
    assert result["provider_used"] == "direct"
    pack = result["context_pack"]
    blob = " ".join(s["text"] for s in pack["snippets"]) + " ".join(pack.get("urls") or [])
    assert "1.61.0" in blob
    assert any("pypi.org/project/playwright" in u for u in pack["urls"])
    assert pack["source_locations"]


@pytest.mark.asyncio
async def test_research_opens_two_sources(ctx: AppContext) -> None:
    # Direct Playwright resolver returns two authoritative URLs.
    result = await ctx.browser.search("Playwright package documentation")
    assert result["ok"] is True
    assert len(result["documents"]) >= 2
    urls = {d["page"]["final_url"] or d["page"]["url"] for d in result["documents"]}
    assert any("pypi.org" in u for u in urls)
    assert any("playwright.dev" in u for u in urls)


@pytest.mark.asyncio
async def test_cancel_session(ctx: AppContext) -> None:
    created = await ctx.browser.create_session()
    sid = created["session"]["session_id"]
    cancelled = await ctx.browser.cancel(sid)
    assert cancelled["ok"] is True
    assert cancelled["cancelled"] is True
    denied = await ctx.browser.open(ARTICLE_URL, session_id=sid)
    assert denied["ok"] is False
    assert denied["error"] == BrowserErrorCode.CANCELLED.value


@pytest.mark.asyncio
async def test_network_unavailable_when_disabled(ctx: AppContext) -> None:
    backend = ctx.browser.backend
    assert isinstance(backend, FakeBrowserBackend)
    backend.network_disabled = True
    result = await ctx.browser.open(ARTICLE_URL)
    assert result["ok"] is False
    assert result["error"] == BrowserErrorCode.NETWORK_UNAVAILABLE.value


@pytest.mark.asyncio
async def test_search_provider_blocked_captcha(ctx: AppContext) -> None:
    query = "obscure widgets zz991122"
    seed_captcha_providers(ctx.browser.backend, query)
    # Disable direct-first so waterfall hits captcha SERPs only.
    ctx.browser.orchestrator.strategy.direct_first = False
    ctx.browser.orchestrator.strategy.max_provider_attempts = 3
    result = await ctx.browser.search(query)
    assert result["ok"] is False
    assert result["error"] == BrowserErrorCode.SEARCH_PROVIDER_BLOCKED.value


@pytest.mark.asyncio
async def test_navigation_budget(ctx: AppContext) -> None:
    ctx.browser.budgets = NavigationBudgets(max_navigations_per_session=3, max_pages_per_session=50)
    ctx.browser.sessions.budgets = ctx.browser.budgets
    created = await ctx.browser.create_session()
    sid = created["session"]["session_id"]
    backend = ctx.browser.backend
    errors: list[str] = []
    for i in range(6):
        url = f"https://example.com/budget-{i}"
        backend.seed(url, f"<html><body>page {i}</body></html>")
        # Force cache miss path each time.
        ctx.browser.page_cache.clear()
        out = await ctx.browser.open(url, session_id=sid)
        if not out.get("ok"):
            errors.append(str(out.get("error") or ""))
            break
    assert errors
    assert any("BUDGET" in e for e in errors)


def test_browser_tools_registered(ctx: AppContext) -> None:
    ids = set(ctx.registry.list_ids())
    assert "browser.search" in ids
    assert "browser.read" in ids
    assert "browser.find" in ids
    assert "browser.open" in ids


def test_developer_implementer_stays_offline(ctx: AppContext) -> None:
    assert DEVELOPER_IMPLEMENTER.allow_network is False
    assert ctx.browser is not None
    # BrowserService is a sibling capability — not an attribute of DeveloperOrchestrator.
    assert not hasattr(ctx.developer, "browser")
    assert "browser.search" in ctx.registry.list_ids()
    assert "developer.plan.request" in ctx.registry.list_ids()


@pytest.mark.asyncio
async def test_persistence_metadata_only(ctx: AppContext) -> None:
    created = await ctx.browser.create_session("jses_persist")
    sid = created["session"]["session_id"]
    opened = await ctx.browser.open(OFFICIAL_PLAYWRIGHT_URL, session_id=sid)
    assert opened["ok"] is True

    # Use the app DB connection to avoid locking the shared sqlite file.
    conn = ctx.db._conn  # noqa: SLF001
    cols_sessions = {
        r[1] for r in conn.execute("PRAGMA table_info(browser_sessions)").fetchall()
    }
    cols_nav = {
        r[1] for r in conn.execute("PRAGMA table_info(browser_navigations)").fetchall()
    }
    banned = {"cookies", "html", "body", "storage_state", "cookie", "dom"}
    assert not (cols_sessions & banned)
    assert not (cols_nav & banned)

    row = conn.execute(
        "SELECT session_id, status FROM browser_sessions WHERE session_id = ?",
        (sid,),
    ).fetchone()
    assert row is not None
    nav = conn.execute(
        "SELECT url_hash, origin FROM browser_navigations WHERE session_id = ?",
        (sid,),
    ).fetchone()
    assert nav is not None
    assert nav[0]


@pytest.mark.asyncio
async def test_voice_e2e_lite_untrusted_prompt(ctx: AppContext) -> None:
    search = await ctx.browser.search("latest version of Playwright")
    assert search["ok"] is True
    pack = WebContextPack.model_validate(search["context_pack"])
    block = WebContextBuilder.format_untrusted_block(pack)
    assert "BEGIN_UNTRUSTED_WEB_DATA" in block

    orch: AiOrchestrator = ctx.ai
    composed = orch._compose_prompt(
        "What is the latest Playwright version?",
        web_context_pack=pack,
    )
    assert "BEGIN_UNTRUSTED_WEB_DATA" in composed
    assert "END_UNTRUSTED_WEB_DATA" in composed
    assert "1.61.0" in composed
