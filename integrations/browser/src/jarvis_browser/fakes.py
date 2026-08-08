from __future__ import annotations

import inspect
import re
from typing import Any, Callable
from urllib.parse import urlparse

from jarvis_browser.extractor import extract_from_html
from jarvis_browser_contracts.errors import BrowserError, BrowserErrorCode
from jarvis_browser_contracts.models import (
    BrowserSession,
    BrowserSessionStatus,
    FindMatch,
    NavigationRequest,
    WebDocument,
    WebPageRef,
)

NavigationPolicyFn = Callable[[str], Any]


_AUTH_HOST_RE = re.compile(
    r"(gmail\.com|mail\.google\.|accounts\.google\.|"
    r"login\.|signin\.|sso\.|bank|paypal\.com|accounts\.microsoft)",
    re.I,
)


class FakeBrowserBackend:
    """In-memory BrowserBackend for unit and policy tests."""

    def __init__(
        self,
        *,
        network_disabled: bool = False,
        pages: dict[str, str] | None = None,
        redirects: dict[str, str] | None = None,
        navigation_policy: NavigationPolicyFn | None = None,
    ) -> None:
        self.pages: dict[str, str] = dict(pages or {})
        self.redirects: dict[str, str] = dict(redirects or {})
        self.network_disabled = network_disabled
        self.navigation_policy = navigation_policy
        self.launched_personal_profile = False
        self.storage_state_written = False
        self.cookies_exposed = False
        self._sessions: dict[str, list[WebDocument]] = {}
        self._closed = False

    def seed(self, url: str, html: str) -> None:
        self.pages[url] = html

    async def status(self) -> dict[str, Any]:
        return {
            "backend": "fake",
            "installed": True,
            "network_disabled": self.network_disabled,
            "personal_profile_used": self.launched_personal_profile,
            "storage_state_written": self.storage_state_written,
            "cookies_exposed": self.cookies_exposed,
        }

    async def _apply_policy(self, url: str) -> None:
        policy = self.navigation_policy
        if policy is None:
            return
        result = policy(url)
        if inspect.isawaitable(result):
            await result  # type: ignore[misc]

    def _is_authenticated_url(self, url: str) -> bool:
        parsed = urlparse(url)
        host_path = f"{parsed.netloc}{parsed.path}"
        return bool(_AUTH_HOST_RE.search(host_path) or _AUTH_HOST_RE.search(url))

    def _follow_redirects(self, url: str, max_redirects: int) -> tuple[str, int]:
        current = url
        count = 0
        seen: set[str] = set()
        while current in self.redirects and count < max_redirects:
            if current in seen:
                break
            seen.add(current)
            current = self.redirects[current]
            count += 1
        if current in self.redirects and count >= max_redirects:
            raise BrowserError(
                BrowserErrorCode.NAVIGATION_REDIRECT_DENIED,
                f"redirect budget exceeded for {url}",
            )
        return current, count

    async def navigate(
        self,
        request: NavigationRequest,
        *,
        session: BrowserSession,
    ) -> WebDocument:
        if self._closed:
            raise BrowserError(BrowserErrorCode.INTERNAL_ERROR, "backend shut down")
        if session.status != BrowserSessionStatus.ACTIVE:
            raise BrowserError(BrowserErrorCode.SESSION_NOT_FOUND, "session not active")
        if self.network_disabled:
            raise BrowserError(
                BrowserErrorCode.NETWORK_UNAVAILABLE,
                "network disabled in FakeBrowserBackend",
            )
        await self._apply_policy(request.url)
        if self._is_authenticated_url(request.url):
            raise BrowserError(
                BrowserErrorCode.AUTHENTICATED_BROWSER_UNSUPPORTED,
                f"authenticated URL unsupported: {request.url}",
            )

        final_url, redirect_count = self._follow_redirects(
            request.url, request.max_redirects
        )
        if self._is_authenticated_url(final_url):
            raise BrowserError(
                BrowserErrorCode.AUTHENTICATED_BROWSER_UNSUPPORTED,
                f"authenticated URL unsupported: {final_url}",
            )

        html = self.pages.get(final_url) or self.pages.get(request.url)
        if html is None:
            raise BrowserError(
                BrowserErrorCode.PAGE_NOT_FOUND,
                f"no fixture for {final_url}",
            )

        doc = extract_from_html(
            html,
            url=request.url,
            status_code=200,
            redirect_count=redirect_count,
        )
        # Reflect final URL after redirects.
        page = doc.page.model_copy(
            update={
                "final_url": final_url,
                "normalized_url": final_url,
                "redirect_count": redirect_count,
            }
        )
        doc = doc.model_copy(update={"page": page})

        docs = self._sessions.setdefault(session.session_id, [])
        docs.append(doc)
        # Attach mutable list for tests (Pydantic models may forbid extra attrs).
        try:
            setattr(session, "current_docs", docs)
        except Exception:
            session.__dict__["current_docs"] = docs  # type: ignore[attr-defined]

        session.current_page_id = doc.page.page_id
        session.page_count = len(docs)
        session.navigation_count += 1
        return doc

    async def find_in_page(
        self,
        *,
        session: BrowserSession,
        query: str,
        max_matches: int = 20,
    ) -> list[FindMatch]:
        docs: list[WebDocument] = getattr(session, "current_docs", None) or self._sessions.get(
            session.session_id, []
        )
        if not docs:
            return []
        current = next(
            (d for d in docs if d.page.page_id == session.current_page_id),
            docs[-1],
        )
        q = (query or "").lower()
        matches: list[FindMatch] = []
        texts = [current.title] + [b.text for b in current.blocks]
        idx = 0
        for text in texts:
            lower = text.lower()
            pos = 0
            while q and (found := lower.find(q, pos)) != -1 and len(matches) < max_matches:
                start = max(0, found - 40)
                end = min(len(text), found + len(query) + 40)
                matches.append(
                    FindMatch(text=text[found : found + len(query)], context=text[start:end], index=idx)
                )
                idx += 1
                pos = found + max(1, len(q))
        return matches

    async def list_tabs(self, *, session: BrowserSession) -> list[WebPageRef]:
        docs: list[WebDocument] = getattr(session, "current_docs", None) or self._sessions.get(
            session.session_id, []
        )
        return [d.page for d in docs]

    async def close_session(self, *, session: BrowserSession) -> None:
        self._sessions.pop(session.session_id, None)
        session.status = BrowserSessionStatus.CLOSED
        session.current_page_id = None
        try:
            setattr(session, "current_docs", [])
        except Exception:
            pass

    async def shutdown(self) -> None:
        self._sessions.clear()
        self._closed = True
