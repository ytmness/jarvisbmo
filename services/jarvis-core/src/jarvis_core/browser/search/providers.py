from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from typing import Any
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

from jarvis_browser_contracts.errors import BrowserError, BrowserErrorCode
from jarvis_browser_contracts.models import (
    BrowserBackend,
    BrowserSession,
    NavigationRequest,
    SearchProviderHealth,
    SearchProviderStatus,
    WebSearchQuery,
    WebSearchResult,
    utc_now,
)

from jarvis_core.browser.ranking import domain_tier

CAPTCHA_MARKERS = ("captcha", "challenge", "cf-challenge", "are you a robot", "verify you are human")


def _detect_captcha(html: str) -> bool:
    lower = (html or "").lower()
    return any(m in lower for m in CAPTCHA_MARKERS)


class _AnchorCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._buf: list[str] = []
        self._in_a = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "a":
            return
        attr = {k.lower(): (v or "") for k, v in attrs}
        href = attr.get("href") or ""
        if href:
            self._href = href
            self._buf = []
            self._in_a = True

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._in_a and self._href:
            text = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            self.links.append((self._href, text))
            self._href = None
            self._buf = []
            self._in_a = False

    def handle_data(self, data: str) -> None:
        if self._in_a:
            self._buf.append(data)


def _unwrap_ddg_redirect(href: str) -> str:
    if "uddg=" in href:
        qs = parse_qs(urlparse(href).query)
        if "uddg" in qs and qs["uddg"]:
            return unquote(qs["uddg"][0])
    return href


def _origin(url: str) -> str:
    try:
        p = urlparse(url)
        if p.scheme and p.netloc:
            return f"{p.scheme}://{p.netloc}"
    except Exception:
        return ""
    return ""


class SearchProviderHealthStore:
    COOLDOWN = timedelta(minutes=15)

    def __init__(self) -> None:
        self._health: dict[str, SearchProviderHealth] = {}

    def get(self, provider: str) -> SearchProviderHealth:
        h = self._health.get(provider)
        if h is None:
            h = SearchProviderHealth(provider=provider)
            self._health[provider] = h
        if h.status == SearchProviderStatus.BLOCKED and h.blocked_until:
            now = utc_now()
            until = h.blocked_until
            if until.tzinfo is None:
                until = until.replace(tzinfo=timezone.utc)
            if now >= until:
                h = SearchProviderHealth(provider=provider, status=SearchProviderStatus.AVAILABLE)
                self._health[provider] = h
        return h

    def is_available(self, provider: str) -> bool:
        h = self.get(provider)
        return h.status not in {
            SearchProviderStatus.BLOCKED,
            SearchProviderStatus.UNAVAILABLE,
        }

    def mark_blocked(self, provider: str, *, error: str = "") -> SearchProviderHealth:
        h = SearchProviderHealth(
            provider=provider,
            status=SearchProviderStatus.BLOCKED,
            blocked_until=utc_now() + self.COOLDOWN,
            last_error=error or BrowserErrorCode.SEARCH_PROVIDER_BLOCKED.value,
        )
        self._health[provider] = h
        return h

    def mark_success(self, provider: str) -> SearchProviderHealth:
        h = SearchProviderHealth(
            provider=provider,
            status=SearchProviderStatus.AVAILABLE,
            last_success_at=utc_now(),
        )
        self._health[provider] = h
        return h


class _BaseHtmlSearchProvider:
    name: str = "base"
    search_url_template: str = ""

    def build_search_url(self, query: str) -> str:
        return self.search_url_template.format(q=quote_plus(query))

    def parse_results(self, html: str, *, provider: str | None = None) -> list[WebSearchResult]:
        raise NotImplementedError

    async def search(
        self,
        query: WebSearchQuery,
        *,
        backend: BrowserBackend,
        session: BrowserSession,
    ) -> list[WebSearchResult]:
        url = self.build_search_url(query.query)
        doc = await backend.navigate(
            NavigationRequest(
                url=url,
                timeout_ms=query.timeout_ms,
                request_id=query.request_id,
                session_id=session.session_id,
            ),
            session=session,
        )
        # Reconstruct approximate HTML-ish text from blocks for captcha check / parse.
        html_bits = [doc.title] + [b.text for b in doc.blocks]
        # Prefer raw fixture pages when backend attached html provenance.
        html = str(doc.metadata.get("html") or "") if doc.metadata else ""
        if not html:
            # Fake backend extractors already strip markup; re-navigate store may keep pages.
            pages = getattr(backend, "pages", None)
            if isinstance(pages, dict):
                html = pages.get(url) or pages.get(doc.page.final_url) or pages.get(doc.page.url) or ""
        if not html:
            html = "\n".join(html_bits)

        if _detect_captcha(html):
            raise BrowserError(
                BrowserErrorCode.SEARCH_PROVIDER_BLOCKED,
                f"provider blocked by captcha: {self.name}",
            )
        results = self.parse_results(html, provider=self.name)
        return results[: int(query.max_results)]


class DuckDuckGoHtmlProvider(_BaseHtmlSearchProvider):
    name = "duckduckgo_html"
    search_url_template = "https://html.duckduckgo.com/html/?q={q}"

    def parse_results(self, html: str, *, provider: str | None = None) -> list[WebSearchResult]:
        if _detect_captcha(html):
            raise BrowserError(
                BrowserErrorCode.SEARCH_PROVIDER_BLOCKED,
                "duckduckgo captcha",
            )
        provider_name = provider or self.name
        results: list[WebSearchResult] = []
        # Preferred: result__a anchors
        for m in re.finditer(
            r'<a[^>]+class="[^"]*result__a[^"]*"[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
            html or "",
            re.I | re.S,
        ):
            href = _unwrap_ddg_redirect(m.group(1))
            title = re.sub(r"<[^>]+>", "", m.group(2))
            title = re.sub(r"\s+", " ", title).strip()
            if not href.startswith("http"):
                continue
            snippet = ""
            # Nearby snippet
            sn = re.search(
                r'class="[^"]*result__snippet[^"]*"[^>]*>(.*?)</(?:a|td|div)',
                html[m.end() : m.end() + 800],
                re.I | re.S,
            )
            if sn:
                snippet = re.sub(r"<[^>]+>", "", sn.group(1))
                snippet = re.sub(r"\s+", " ", snippet).strip()
            results.append(
                WebSearchResult(
                    title=title or href,
                    url=href,
                    snippet=snippet,
                    origin=_origin(href),
                    rank=len(results) + 1,
                    provider=provider_name,
                    tier=domain_tier(href),
                )
            )
        if results:
            return results
        # Fallback: collect external http(s) anchors.
        parser = _AnchorCollector()
        try:
            parser.feed(html or "")
            parser.close()
        except Exception:
            return results
        for href, text in parser.links:
            href = _unwrap_ddg_redirect(href)
            if not href.startswith("http"):
                continue
            if "duckduckgo.com" in href:
                continue
            results.append(
                WebSearchResult(
                    title=text or href,
                    url=href,
                    snippet="",
                    origin=_origin(href),
                    rank=len(results) + 1,
                    provider=provider_name,
                    tier=domain_tier(href),
                )
            )
            if len(results) >= 8:
                break
        return results


class BraveWebProvider(_BaseHtmlSearchProvider):
    name = "brave_web"
    search_url_template = "https://search.brave.com/search?q={q}"

    def parse_results(self, html: str, *, provider: str | None = None) -> list[WebSearchResult]:
        if _detect_captcha(html):
            raise BrowserError(
                BrowserErrorCode.SEARCH_PROVIDER_BLOCKED,
                "brave captcha",
            )
        provider_name = provider or self.name
        results: list[WebSearchResult] = []
        for m in re.finditer(
            r'<a[^>]+href="(https?://[^"]+)"[^>]*>(.*?)</a>',
            html or "",
            re.I | re.S,
        ):
            href = m.group(1)
            if "search.brave.com" in href or "brave.com/search" in href:
                continue
            title = re.sub(r"<[^>]+>", "", m.group(2))
            title = re.sub(r"\s+", " ", title).strip()
            if not title or len(title) < 2:
                continue
            results.append(
                WebSearchResult(
                    title=title,
                    url=href,
                    snippet="",
                    origin=_origin(href),
                    rank=len(results) + 1,
                    provider=provider_name,
                    tier=domain_tier(href),
                )
            )
            if len(results) >= 8:
                break
        return results


class BingWebProvider(_BaseHtmlSearchProvider):
    name = "bing_web"
    search_url_template = "https://www.bing.com/search?q={q}"

    def parse_results(self, html: str, *, provider: str | None = None) -> list[WebSearchResult]:
        if _detect_captcha(html):
            raise BrowserError(
                BrowserErrorCode.SEARCH_PROVIDER_BLOCKED,
                "bing captcha",
            )
        provider_name = provider or self.name
        results: list[WebSearchResult] = []
        for m in re.finditer(
            r'<li class="b_algo".*?<h2>\s*<a[^>]+href="(https?://[^"]+)"[^>]*>(.*?)</a>',
            html or "",
            re.I | re.S,
        ):
            href = m.group(1)
            title = re.sub(r"<[^>]+>", "", m.group(2))
            title = re.sub(r"\s+", " ", title).strip()
            results.append(
                WebSearchResult(
                    title=title or href,
                    url=href,
                    snippet="",
                    origin=_origin(href),
                    rank=len(results) + 1,
                    provider=provider_name,
                    tier=domain_tier(href),
                )
            )
            if len(results) >= 8:
                break
        if results:
            return results
        for m in re.finditer(
            r'<a[^>]+href="(https?://[^"]+)"[^>]*>(.*?)</a>',
            html or "",
            re.I | re.S,
        ):
            href = m.group(1)
            if "bing.com" in href or ("microsoft.com" in href and "learn.microsoft" not in href):
                continue
            title = re.sub(r"<[^>]+>", "", m.group(2))
            title = re.sub(r"\s+", " ", title).strip()
            if not title:
                continue
            results.append(
                WebSearchResult(
                    title=title,
                    url=href,
                    snippet="",
                    origin=_origin(href),
                    rank=len(results) + 1,
                    provider=provider_name,
                    tier=domain_tier(href),
                )
            )
            if len(results) >= 8:
                break
        return results


def default_providers() -> dict[str, _BaseHtmlSearchProvider]:
    return {
        DuckDuckGoHtmlProvider.name: DuckDuckGoHtmlProvider(),
        BraveWebProvider.name: BraveWebProvider(),
        BingWebProvider.name: BingWebProvider(),
    }
