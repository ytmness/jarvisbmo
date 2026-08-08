from __future__ import annotations

from typing import Any, Awaitable, Callable

from jarvis_browser_contracts.errors import BrowserError, BrowserErrorCode
from jarvis_browser_contracts.models import (
    BrowserBackend,
    BrowserSession,
    NavigationRequest,
    SearchStrategy,
    WebDocument,
    WebSearchQuery,
    WebSearchResult,
)

from jarvis_core.browser.cache import SearchResultCache
from jarvis_core.browser.ranking import domain_tier
from jarvis_core.browser.search.direct import DirectSourceResolver
from jarvis_core.browser.search.providers import (
    SearchProviderHealthStore,
    default_providers,
)

OpenPageFn = Callable[[str, BrowserSession], Awaitable[WebDocument]]


class SearchOrchestrator:
    def __init__(
        self,
        *,
        backend: BrowserBackend,
        strategy: SearchStrategy | None = None,
        health: SearchProviderHealthStore | None = None,
        cache: SearchResultCache | None = None,
        direct: DirectSourceResolver | None = None,
        open_page: OpenPageFn | None = None,
    ) -> None:
        self.backend = backend
        self.strategy = strategy or SearchStrategy()
        self.health = health or SearchProviderHealthStore()
        self.cache = cache or SearchResultCache()
        self.direct = direct or DirectSourceResolver()
        self.providers = default_providers()
        self._open_page = open_page

    async def _navigate(self, url: str, session: BrowserSession) -> WebDocument:
        if self._open_page is not None:
            return await self._open_page(url, session)
        return await self.backend.navigate(
            NavigationRequest(url=url, session_id=session.session_id),
            session=session,
        )

    async def search(
        self,
        query: WebSearchQuery,
        *,
        session: BrowserSession,
    ) -> dict[str, Any]:
        strategy = self.strategy.model_copy(
            update={
                "max_results": query.max_results or self.strategy.max_results,
                "freshness_required": query.freshness_required or self.strategy.freshness_required,
                "preferred_domains": query.preferred_domains or self.strategy.preferred_domains,
            }
        )
        results: list[WebSearchResult] = []
        documents: list[WebDocument] = []
        provider_used: str | None = None
        blocked_providers: list[str] = []

        # 1) Direct-first authoritative sources.
        if strategy.direct_first:
            hit = self.direct.resolve(query.query)
            if hit and hit.urls:
                provider_used = "direct"
                for url in hit.urls[: strategy.max_pages_to_open]:
                    try:
                        doc = await self._navigate(url, session)
                        documents.append(doc)
                        results.append(
                            WebSearchResult(
                                title=doc.title or url,
                                url=doc.page.final_url or url,
                                snippet=(doc.blocks[0].text if doc.blocks else "")[:240],
                                origin=doc.page.origin,
                                rank=len(results) + 1,
                                provider="direct",
                                tier=domain_tier(url),
                            )
                        )
                    except BrowserError:
                        continue
                if documents:
                    return {
                        "results": results,
                        "documents": documents,
                        "provider_used": provider_used,
                        "blocked_providers": blocked_providers,
                        "knowledge_target": hit.target.value,
                    }

        # 2) Provider waterfall.
        order = list(strategy.provider_order)
        if query.allowed_providers:
            allowed = set(query.allowed_providers)
            order = [p for p in order if p in allowed]
        attempts = 0
        for name in order:
            if attempts >= strategy.max_provider_attempts:
                break
            if not self.health.is_available(name):
                blocked_providers.append(name)
                continue
            provider = self.providers.get(name)
            if provider is None:
                continue
            cache_key = self.cache.make_key(query.query, name)
            cached = self.cache.get(
                cache_key,
                freshness_required=strategy.freshness_required,
            )
            try:
                if cached is not None:
                    provider_results = list(cached.value)
                else:
                    attempts += 1
                    provider_results = await provider.search(
                        query, backend=self.backend, session=session
                    )
                    self.cache.put_results(
                        query.query,
                        name,
                        provider_results,
                        freshness_required=strategy.freshness_required,
                    )
                self.health.mark_success(name)
                provider_used = name
                results = sorted(
                    provider_results,
                    key=lambda r: (r.tier.value, r.rank),
                )[: strategy.max_results]
                break
            except BrowserError as exc:
                if exc.code == BrowserErrorCode.SEARCH_PROVIDER_BLOCKED:
                    self.health.mark_blocked(name, error=exc.message)
                    blocked_providers.append(name)
                    continue
                if exc.code == BrowserErrorCode.NETWORK_UNAVAILABLE:
                    raise
                blocked_providers.append(name)
                continue

        if not results and not documents:
            if blocked_providers and all(
                not self.health.is_available(p) for p in order if p in self.providers
            ):
                raise BrowserError(
                    BrowserErrorCode.SEARCH_PROVIDER_BLOCKED,
                    "all search providers blocked",
                )
            raise BrowserError(
                BrowserErrorCode.NETWORK_UNAVAILABLE,
                "no search results available",
            )

        # 3) Open top ranked pages for evidence (not just snippets).
        opened = 0
        seen_urls: set[str] = {d.page.final_url or d.page.url for d in documents}
        ranked = sorted(results, key=lambda r: (r.tier.value, r.rank))
        for item in ranked:
            if opened >= strategy.max_pages_to_open:
                break
            url = item.url
            if url in seen_urls:
                continue
            try:
                doc = await self._navigate(url, session)
                documents.append(doc)
                seen_urls.add(doc.page.final_url or url)
                opened += 1
            except BrowserError:
                continue

        return {
            "results": results,
            "documents": documents,
            "provider_used": provider_used,
            "blocked_providers": blocked_providers,
        }
