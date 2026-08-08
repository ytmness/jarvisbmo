from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Awaitable, Callable

from jarvis_browser_contracts.errors import BrowserError, BrowserErrorCode
from jarvis_browser_contracts.models import (
    BrowserBackend,
    BrowserSession,
    NavigationRequest,
    SearchStrategy,
    WebDocument,
    WebSearchQuery,
)
from jarvis_contracts.models import EventEnvelope
from jarvis_events.bus import InMemoryEventBus

from jarvis_core.browser.cache import PageCache, SearchResultCache
from jarvis_core.browser.context import WebContextBuilder
from jarvis_core.browser.policy import NavigationBudgets, NavigationPolicy, hash_url
from jarvis_core.browser.ranking import domain_tier
from jarvis_core.browser.search.orchestrator import SearchOrchestrator
from jarvis_core.browser.search.providers import SearchProviderHealthStore
from jarvis_core.browser.session import BrowserSessionManager

EmitFn = Callable[[str, dict[str, Any]], Awaitable[None]]


class BrowserService:
    def __init__(
        self,
        *,
        backend: BrowserBackend,
        policy: NavigationPolicy | None = None,
        budgets: NavigationBudgets | None = None,
        bus: InMemoryEventBus | None = None,
        repo_root: Path | str | None = None,
        emit: EmitFn | None = None,
        strategy: SearchStrategy | None = None,
    ) -> None:
        self.backend = backend
        self.budgets = budgets or NavigationBudgets()
        self.policy = policy or NavigationPolicy(self.budgets)
        self.bus = bus
        self.repo_root = Path(repo_root) if repo_root else None
        self._emit_fn = emit
        self.sessions = BrowserSessionManager(self.budgets)
        self.page_cache = PageCache()
        self.search_cache = SearchResultCache()
        self.health = SearchProviderHealthStore()
        self._docs: dict[str, list[WebDocument]] = {}
        self.orchestrator = SearchOrchestrator(
            backend=backend,
            strategy=strategy or SearchStrategy(),
            health=self.health,
            cache=self.search_cache,
            open_page=self._open_for_orchestrator,
        )
        # Wire backend policy hooks when supported.
        if hasattr(backend, "navigation_policy"):
            try:
                backend.navigation_policy = self._backend_policy_hook  # type: ignore[attr-defined]
            except Exception:
                pass
        if hasattr(backend, "validate_url_fn"):
            try:
                backend.validate_url_fn = self._validate_url_bool  # type: ignore[attr-defined]
            except Exception:
                pass

    def _backend_policy_hook(self, url: str) -> None:
        decision = self.policy.evaluate(url)
        if not decision.allowed:
            raise BrowserError(decision.code or BrowserErrorCode.NAVIGATION_SCHEME_DENIED, decision.message)

    def _validate_url_bool(self, url: str) -> bool:
        return bool(self.policy.evaluate(url).allowed)

    async def _emit(self, event_type: str, payload: dict[str, Any]) -> None:
        if self._emit_fn is not None:
            await self._emit_fn(event_type, payload)
            return
        if self.bus is None:
            return
        await self.bus.publish(
            EventEnvelope(
                event_type=event_type,
                session_id=payload.get("jarvis_session_id") or payload.get("session_id"),
                source="core",
                payload=payload,
            )
        )

    async def status(self) -> dict[str, Any]:
        backend_status = await self.backend.status()
        return {
            "available": True,
            "sessions": len([s for s in self.sessions.list_sessions() if s.status.value == "active"]),
            "budgets": {
                "max_pages_per_session": self.budgets.max_pages_per_session,
                "max_navigations_per_session": self.budgets.max_navigations_per_session,
                "max_redirects": self.budgets.max_redirects,
                "max_context_chars": self.budgets.max_context_chars,
            },
            "backend": backend_status,
        }

    async def runtime_status(self) -> dict[str, Any]:
        return await self.backend.status()

    async def create_session(self, jarvis_session_id: str | None = None) -> dict[str, Any]:
        session = self.sessions.create(jarvis_session_id)
        self._docs.setdefault(session.session_id, [])
        await self._emit(
            "browser.session.created",
            {
                "session_id": session.session_id,
                "jarvis_session_id": jarvis_session_id,
                "mode": session.mode.value,
                "status": session.status.value,
                "created_at": session.created_at.isoformat(),
                "expires_at": session.expires_at.isoformat(),
            },
        )
        return {"ok": True, "session": session.model_dump(mode="json")}

    def list_sessions(self) -> list[dict[str, Any]]:
        return [s.model_dump(mode="json") for s in self.sessions.list_sessions()]

    def get_session(self, session_id: str) -> dict[str, Any]:
        try:
            session = self.sessions.get(session_id)
        except BrowserError as exc:
            return {"ok": False, "error": exc.code.value, "message": exc.message}
        return {"ok": True, "session": session.model_dump(mode="json")}

    async def close_session(self, session_id: str) -> dict[str, Any]:
        try:
            session = self.sessions.get(session_id)
        except BrowserError as exc:
            return {"ok": False, "error": exc.code.value, "message": exc.message}
        try:
            await self.backend.close_session(session=session)
        except Exception:
            pass
        closed = self.sessions.close(session_id)
        self._docs.pop(session_id, None)
        await self._emit(
            "browser.session.closed",
            {
                "session_id": session_id,
                "jarvis_session_id": closed.jarvis_session_id,
                "status": closed.status.value,
            },
        )
        return {"ok": True, "session": closed.model_dump(mode="json")}

    async def cancel(self, session_id: str) -> dict[str, Any]:
        try:
            session = self.sessions.cancel(session_id)
        except BrowserError as exc:
            return {"ok": False, "error": exc.code.value, "message": exc.message}
        return {"ok": True, "session_id": session.session_id, "cancelled": True}

    def _require_session(self, session_id: str | None, jarvis_session_id: str | None = None) -> BrowserSession:
        if session_id:
            return self.sessions.ensure_active(session_id)
        if jarvis_session_id:
            existing = self.sessions.get_by_jarvis(jarvis_session_id)
            if existing and existing.status.value == "active":
                return existing
        return self.sessions.create(jarvis_session_id)

    async def _require_session_recorded(
        self, session_id: str | None, jarvis_session_id: str | None = None
    ) -> BrowserSession:
        """Resolve session, emitting persistence events when a new one is created."""
        if session_id:
            return self.sessions.ensure_active(session_id)
        if jarvis_session_id:
            existing = self.sessions.get_by_jarvis(jarvis_session_id)
            if existing and existing.status.value == "active":
                return existing
        created = await self.create_session(jarvis_session_id)
        return self.sessions.get(created["session"]["session_id"])

    async def _open_for_orchestrator(self, url: str, session: BrowserSession) -> WebDocument:
        result = await self.open(url, session_id=session.session_id, _internal=True)
        if not result.get("ok"):
            raise BrowserError(result.get("error") or BrowserErrorCode.INTERNAL_ERROR, result.get("message") or "")
        return WebDocument.model_validate(result["document"])

    async def open(
        self,
        url: str,
        *,
        session_id: str | None = None,
        jarvis_session_id: str | None = None,
        _internal: bool = False,
    ) -> dict[str, Any]:
        try:
            session = await self._require_session_recorded(session_id, jarvis_session_id)
            self.sessions.check_navigation_budget(session.session_id)
            if self.sessions.is_cancelled(session.session_id):
                raise BrowserError(BrowserErrorCode.CANCELLED, "session cancelled")

            decision = self.policy.evaluate(url)
            await self._emit(
                "browser.navigation.started",
                {
                    "session_id": session.session_id,
                    "url_hash": decision.url_hash or hash_url(url),
                    "origin": decision.origin,
                    "host": decision.host,
                },
            )
            if not decision.allowed:
                await self._emit(
                    "browser.navigation.denied",
                    {
                        "session_id": session.session_id,
                        "url_hash": decision.url_hash or hash_url(url),
                        "origin": decision.origin,
                        "error_code": decision.code,
                        "credentials_redacted": decision.credentials_redacted,
                    },
                )
                return {
                    "ok": False,
                    "error": decision.code,
                    "message": decision.message,
                    "decision": decision.to_dict(),
                }

            cache_key = self.page_cache.make_key(decision.sanitized_url)
            cached = self.page_cache.get(cache_key)
            started = time.perf_counter()
            if cached is not None:
                doc = cached.value
                duration_ms = int((time.perf_counter() - started) * 1000)
            else:
                request = NavigationRequest(
                    url=decision.sanitized_url,
                    timeout_ms=self.budgets.navigation_timeout_ms,
                    max_redirects=self.budgets.max_redirects,
                    session_id=session.session_id,
                )
                doc = await self.backend.navigate(request, session=session)
                # Revalidate final URL / redirects.
                final = doc.page.final_url or doc.page.url
                if final and final != decision.sanitized_url:
                    recheck = self.policy.evaluate(final, redirect_depth=doc.page.redirect_count)
                    if not recheck.allowed:
                        await self._emit(
                            "browser.navigation.denied",
                            {
                                "session_id": session.session_id,
                                "url_hash": recheck.url_hash,
                                "origin": recheck.origin,
                                "error_code": recheck.code,
                                "redirect": True,
                            },
                        )
                        return {
                            "ok": False,
                            "error": recheck.code,
                            "message": recheck.message,
                            "decision": recheck.to_dict(),
                        }
                # Attach url_hash on page
                page = doc.page.model_copy(
                    update={"url_hash": hash_url(doc.page.final_url or doc.page.url)}
                )
                doc = doc.model_copy(update={"page": page})
                self.page_cache.put(cache_key, doc)
                duration_ms = int((time.perf_counter() - started) * 1000)

            docs = self._docs.setdefault(session.session_id, [])
            docs.append(doc)
            try:
                self.sessions.attach_page(session.session_id, doc.page)
            except BrowserError as exc:
                if exc.code != BrowserErrorCode.SESSION_LIMIT:
                    raise
            # Budget navigation count (backend may also increment).
            if session.navigation_count < self.budgets.max_navigations_per_session:
                # Prefer backend-maintained count; ensure at least +1 path for cache hits.
                if cached is not None:
                    session.navigation_count += 1

            await self._emit(
                "browser.navigation.completed",
                {
                    "session_id": session.session_id,
                    "url_hash": doc.page.url_hash or hash_url(doc.page.final_url or doc.page.url),
                    "origin": doc.page.origin,
                    "domain": decision.host,
                    "status_code": doc.page.status_code,
                    "redirect_count": doc.page.redirect_count,
                    "duration_ms": duration_ms,
                    "denied": False,
                    "page_id": doc.page.page_id,
                    "tier": domain_tier(doc.page.final_url or doc.page.url).value,
                },
            )
            return {
                "ok": True,
                "document": doc.model_dump(mode="json"),
                "session_id": session.session_id,
                "decision": decision.to_dict(),
            }
        except BrowserError as exc:
            await self._emit(
                "browser.navigation.denied",
                {
                    "session_id": session_id,
                    "error_code": exc.code.value,
                    "url_hash": hash_url(url),
                },
            )
            return {"ok": False, "error": exc.code.value, "message": exc.message}

    async def search(
        self,
        query: str,
        *,
        session_id: str | None = None,
        jarvis_session_id: str | None = None,
        preferred_domains: list[str] | None = None,
        freshness: bool = False,
        max_results: int = 8,
    ) -> dict[str, Any]:
        try:
            session = await self._require_session_recorded(session_id, jarvis_session_id)
            wsq = WebSearchQuery(
                query=query,
                max_results=max_results,
                preferred_domains=preferred_domains or [],
                freshness_required=freshness,
                session_id=session.session_id,
            )
            orchestrated = await self.orchestrator.search(wsq, session=session)
            documents: list[WebDocument] = orchestrated["documents"]
            for doc in documents:
                self._docs.setdefault(session.session_id, []).append(doc)
            pack = WebContextBuilder.build(
                documents,
                max_chars=self.budgets.max_context_chars,
            )
            await self._emit(
                "browser.search.completed",
                {
                    "session_id": session.session_id,
                    "provider_used": orchestrated.get("provider_used"),
                    "blocked_providers": orchestrated.get("blocked_providers") or [],
                    "result_count": len(orchestrated.get("results") or []),
                    "document_count": len(documents),
                    "context_pack_id": pack.context_pack_id,
                },
            )
            await self._emit(
                "browser.context.created",
                {
                    "session_id": session.session_id,
                    "context_pack_id": pack.context_pack_id,
                    "snippet_count": len(pack.snippets),
                    "total_chars": pack.total_chars,
                    "truncation": pack.truncation,
                    "redaction_count": len(pack.redactions),
                    "retrieved_at": pack.retrieved_at.isoformat(),
                    "expires_at": pack.expires_at.isoformat(),
                },
            )
            return {
                "ok": True,
                "session_id": session.session_id,
                "results": [r.model_dump(mode="json") for r in orchestrated["results"]],
                "documents": [d.model_dump(mode="json") for d in documents],
                "context_pack": pack.model_dump(mode="json"),
                "provider_used": orchestrated.get("provider_used"),
                "blocked_providers": orchestrated.get("blocked_providers") or [],
            }
        except BrowserError as exc:
            return {"ok": False, "error": exc.code.value, "message": exc.message}

    async def read(
        self,
        session_id: str,
        *,
        page_id: str | None = None,
        max_chars: int = 8000,
    ) -> dict[str, Any]:
        try:
            session = self.sessions.ensure_active(session_id)
            docs = list(self._docs.get(session_id) or [])
            # Prefer session.current_docs from backend if present.
            backend_docs = getattr(session, "current_docs", None)
            if backend_docs:
                docs = list(backend_docs)
            if page_id:
                docs = [d for d in docs if d.page.page_id == page_id]
            if not docs:
                return {
                    "ok": False,
                    "error": BrowserErrorCode.PAGE_NOT_FOUND.value,
                    "message": "no documents in session",
                }
            pack = WebContextBuilder.build(
                docs,
                max_chars=min(int(max_chars), self.budgets.max_context_chars),
            )
            await self._emit(
                "browser.context.created",
                {
                    "session_id": session_id,
                    "context_pack_id": pack.context_pack_id,
                    "snippet_count": len(pack.snippets),
                    "total_chars": pack.total_chars,
                    "truncation": pack.truncation,
                    "redaction_count": len(pack.redactions),
                    "retrieved_at": pack.retrieved_at.isoformat(),
                    "expires_at": pack.expires_at.isoformat(),
                },
            )
            return {"ok": True, "context_pack": pack.model_dump(mode="json")}
        except BrowserError as exc:
            return {"ok": False, "error": exc.code.value, "message": exc.message}

    async def find(
        self,
        session_id: str,
        query: str,
        *,
        max_matches: int = 20,
    ) -> dict[str, Any]:
        try:
            session = self.sessions.ensure_active(session_id)
            matches = await self.backend.find_in_page(
                session=session,
                query=query,
                max_matches=max_matches,
            )
            return {
                "ok": True,
                "matches": [m.model_dump(mode="json") for m in matches],
                "count": len(matches),
            }
        except BrowserError as exc:
            return {"ok": False, "error": exc.code.value, "message": exc.message}

    async def links(self, session_id: str) -> dict[str, Any]:
        try:
            session = self.sessions.ensure_active(session_id)
            docs = getattr(session, "current_docs", None) or self._docs.get(session_id) or []
            if not docs:
                return {"ok": True, "links": []}
            current = next(
                (d for d in docs if d.page.page_id == session.current_page_id),
                docs[-1],
            )
            return {
                "ok": True,
                "links": [lnk.model_dump(mode="json") for lnk in current.links],
                "page_id": current.page.page_id,
            }
        except BrowserError as exc:
            return {"ok": False, "error": exc.code.value, "message": exc.message}

    async def tabs(self, session_id: str) -> dict[str, Any]:
        try:
            session = self.sessions.ensure_active(session_id)
            tabs = await self.backend.list_tabs(session=session)
            return {
                "ok": True,
                "tabs": [t.model_dump(mode="json") for t in tabs],
                "current_page_id": session.current_page_id,
            }
        except BrowserError as exc:
            return {"ok": False, "error": exc.code.value, "message": exc.message}

    async def handle_tool(self, tool_id: str, args: dict[str, Any]) -> dict[str, Any]:
        """Dispatch tool args returning {ok, ...} dictionaries."""
        args = dict(args)
        args.pop("_action_id", None)
        try:
            if tool_id == "browser.search":
                return await self.search(
                    str(args.get("query") or ""),
                    session_id=args.get("session_id"),
                    preferred_domains=list(args.get("preferred_domains") or []),
                    freshness=bool(args.get("freshness") or False),
                    max_results=int(args.get("max_results") or 8),
                )
            if tool_id == "browser.read":
                sid = str(args.get("session_id") or "")
                if not sid:
                    return {
                        "ok": False,
                        "error": BrowserErrorCode.INVALID_ARGUMENT.value,
                        "message": "session_id required",
                    }
                return await self.read(
                    sid,
                    page_id=args.get("page_id"),
                    max_chars=int(args.get("max_chars") or 8000),
                )
            if tool_id == "browser.find":
                sid = str(args.get("session_id") or "")
                if not sid:
                    return {
                        "ok": False,
                        "error": BrowserErrorCode.INVALID_ARGUMENT.value,
                        "message": "session_id required",
                    }
                return await self.find(
                    sid,
                    str(args.get("query") or ""),
                    max_matches=int(args.get("max_matches") or 20),
                )
            if tool_id == "browser.open":
                return await self.open(
                    str(args.get("url") or ""),
                    session_id=args.get("session_id"),
                )
            return {
                "ok": False,
                "error": BrowserErrorCode.INVALID_ARGUMENT.value,
                "message": f"unknown browser tool: {tool_id}",
            }
        except BrowserError as exc:
            return {"ok": False, "error": exc.code.value, "message": exc.message}
