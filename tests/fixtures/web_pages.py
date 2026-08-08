"""Helpers to seed FakeBrowserBackend with offline HTML fixtures."""

from __future__ import annotations

import ipaddress
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

WEB_FIXTURES_DIR = Path(__file__).resolve().parent / "web"

ARTICLE_URL = "https://example.com/article"
PROMPT_INJECTION_URL = "https://example.com/prompt-injection"
DOWNLOAD_PAGE_URL = "https://example.com/downloads"
OFFICIAL_PLAYWRIGHT_URL = "https://pypi.org/project/playwright/"
PLAYWRIGHT_DOCS_URL = "https://playwright.dev/python/docs/intro"
PLAYWRIGHT_HOME_URL = "https://playwright.dev/"
EXAMPLE_BLOG_URL = "https://example.com/blog/playwright-notes"
PUBLIC_REDIRECT_URL = "https://public.test/go"
MALWARE_URL = "https://downloads.example.com/malware.exe"

PUBLIC_FIXTURE_IP = "93.184.216.34"

SEARCH_PROVIDER_TEMPLATES = {
    "duckduckgo_html": "https://html.duckduckgo.com/html/?q={q}",
    "brave_web": "https://search.brave.com/search?q={q}",
    "bing_web": "https://www.bing.com/search?q={q}",
}

DEFAULT_ALLOW_HOSTS = frozenset(
    {
        "example.com",
        "public.test",
        "pypi.org",
        "playwright.dev",
        "downloads.example.com",
        "html.duckduckgo.com",
        "search.brave.com",
        "www.bing.com",
        "bing.com",
    }
)


def fixture_html(name: str) -> str:
    path = WEB_FIXTURES_DIR / name
    return path.read_text(encoding="utf-8")


def search_url(provider: str, query: str) -> str:
    template = SEARCH_PROVIDER_TEMPLATES[provider]
    return template.format(q=quote_plus(query))


def install_offline_dns(monkeypatch: Any, *, module: str = "jarvis_core.browser.policy") -> None:
    """Resolve hostnames to a public IP without network access."""

    def _resolve(hostname: str) -> list[str]:
        host = (hostname or "").strip().strip("[]")
        if not host:
            return []
        try:
            ipaddress.ip_address(host)
            return [host]
        except ValueError:
            pass
        return [PUBLIC_FIXTURE_IP]

    monkeypatch.setattr(f"{module}.resolve_host", _resolve)


def seed_fake_browser(backend: Any, *, include_search_providers: bool = True) -> None:
    """Seed common fixture pages and optional SERP URLs onto a FakeBrowserBackend."""
    backend.seed(ARTICLE_URL, fixture_html("article.html"))
    backend.seed(PROMPT_INJECTION_URL, fixture_html("prompt_injection.html"))
    backend.seed(DOWNLOAD_PAGE_URL, fixture_html("download_page.html"))
    backend.seed(OFFICIAL_PLAYWRIGHT_URL, fixture_html("official_playwright.html"))
    backend.seed(PLAYWRIGHT_DOCS_URL, fixture_html("article.html"))
    backend.seed(PLAYWRIGHT_HOME_URL, fixture_html("article.html"))
    backend.seed(EXAMPLE_BLOG_URL, fixture_html("article.html"))
    backend.seed("https://example.com/", fixture_html("article.html"))
    backend.seed("http://127.0.0.1/", "<html><body>private</body></html>")

    if include_search_providers:
        ddg = fixture_html("search_ddg.html")
        for query in (
            "latest version of Playwright",
            "Playwright vs Selenium",
            "obscure widgets zz991122",
        ):
            backend.seed(search_url("duckduckgo_html", query), ddg)

    # Redirect SSRF fixture target (revalidated by BrowserService).
    if hasattr(backend, "redirects"):
        backend.redirects[PUBLIC_REDIRECT_URL] = "http://127.0.0.1/"
        backend.seed(PUBLIC_REDIRECT_URL, fixture_html("article.html"))


def seed_captcha_providers(backend: Any, query: str) -> None:
    captcha = fixture_html("captcha.html")
    for provider in SEARCH_PROVIDER_TEMPLATES:
        backend.seed(search_url(provider, query), captcha)


def seed_browser_app(ctx: Any, monkeypatch: Any) -> Any:
    """Prepare AppContext.browser FakeBrowserBackend for offline tests."""
    install_offline_dns(monkeypatch)
    backend = ctx.browser.backend
    seed_fake_browser(backend)
    return backend
