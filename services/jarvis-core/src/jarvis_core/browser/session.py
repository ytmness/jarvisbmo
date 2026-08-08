from __future__ import annotations

import asyncio
from typing import Any

from jarvis_browser_contracts.errors import BrowserError, BrowserErrorCode
from jarvis_browser_contracts.models import (
    BrowserSession,
    BrowserSessionMode,
    BrowserSessionStatus,
    utc_now,
)

from jarvis_core.browser.policy import NavigationBudgets


class BrowserSessionManager:
    """One active BrowserSession per jarvis_session_id."""

    def __init__(self, budgets: NavigationBudgets | None = None) -> None:
        self.budgets = budgets or NavigationBudgets()
        self._by_id: dict[str, BrowserSession] = {}
        self._by_jarvis: dict[str, str] = {}
        self._pages: dict[str, list[Any]] = {}
        self._cancel: dict[str, asyncio.Event] = {}

    def create(self, jarvis_session_id: str | None = None) -> BrowserSession:
        if jarvis_session_id:
            existing_id = self._by_jarvis.get(jarvis_session_id)
            if existing_id and existing_id in self._by_id:
                session = self._by_id[existing_id]
                if session.status == BrowserSessionStatus.ACTIVE:
                    return session
        session = BrowserSession(
            jarvis_session_id=jarvis_session_id,
            mode=BrowserSessionMode.EPHEMERAL,
            status=BrowserSessionStatus.ACTIVE,
            byte_budget=self.budgets.max_page_bytes,
        )
        self._by_id[session.session_id] = session
        self._pages[session.session_id] = []
        self._cancel[session.session_id] = asyncio.Event()
        if jarvis_session_id:
            self._by_jarvis[jarvis_session_id] = session.session_id
        return session

    def get(self, session_id: str) -> BrowserSession:
        session = self._by_id.get(session_id)
        if session is None:
            raise BrowserError(BrowserErrorCode.SESSION_NOT_FOUND, f"session not found: {session_id}")
        return session

    def get_by_jarvis(self, jarvis_session_id: str) -> BrowserSession | None:
        sid = self._by_jarvis.get(jarvis_session_id)
        if not sid:
            return None
        return self._by_id.get(sid)

    def list_sessions(self) -> list[BrowserSession]:
        return list(self._by_id.values())

    def ensure_active(self, session_id: str) -> BrowserSession:
        session = self.get(session_id)
        if session.status != BrowserSessionStatus.ACTIVE:
            raise BrowserError(BrowserErrorCode.SESSION_NOT_FOUND, "session not active")
        if self.is_cancelled(session_id):
            raise BrowserError(BrowserErrorCode.CANCELLED, "session cancelled")
        return session

    def attach_page(self, session_id: str, page_ref: Any) -> None:
        session = self.ensure_active(session_id)
        pages = self._pages.setdefault(session_id, [])
        if len(pages) >= int(self.budgets.max_pages_per_session):
            raise BrowserError(
                BrowserErrorCode.SESSION_LIMIT,
                "max_pages_per_session exceeded",
            )
        pages.append(page_ref)
        session.page_count = len(pages)
        page_id = getattr(page_ref, "page_id", None)
        if page_id:
            session.current_page_id = page_id

    def pages(self, session_id: str) -> list[Any]:
        return list(self._pages.get(session_id) or [])

    def check_navigation_budget(self, session_id: str) -> None:
        session = self.ensure_active(session_id)
        if session.navigation_count >= int(self.budgets.max_navigations_per_session):
            raise BrowserError(
                BrowserErrorCode.NAVIGATION_BUDGET_EXCEEDED,
                "max_navigations_per_session exceeded",
            )

    def record_navigation(self, session_id: str) -> None:
        session = self.ensure_active(session_id)
        session.navigation_count += 1

    def cancel_event(self, session_id: str) -> asyncio.Event:
        ev = self._cancel.get(session_id)
        if ev is None:
            ev = asyncio.Event()
            self._cancel[session_id] = ev
        return ev

    def is_cancelled(self, session_id: str) -> bool:
        ev = self._cancel.get(session_id)
        return bool(ev and ev.is_set())

    def cancel(self, session_id: str) -> BrowserSession:
        session = self.get(session_id)
        self.cancel_event(session_id).set()
        return session

    def close(self, session_id: str) -> BrowserSession:
        session = self.get(session_id)
        session.status = BrowserSessionStatus.CLOSED
        session.current_page_id = None
        closed_at = utc_now()
        try:
            session.__dict__["closed_at"] = closed_at
        except Exception:
            pass
        self._pages.pop(session_id, None)
        self._cancel.pop(session_id, None)
        if session.jarvis_session_id and self._by_jarvis.get(session.jarvis_session_id) == session_id:
            self._by_jarvis.pop(session.jarvis_session_id, None)
        return session
