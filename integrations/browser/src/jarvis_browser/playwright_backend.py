from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable

from jarvis_browser.downloads import quarantine_dir
from jarvis_browser.env import scrub_process_env_secrets
from jarvis_browser.extractor import EXTRACT_DOCUMENT_JS, document_from_extract_payload
from jarvis_browser.runtime import PlaywrightRuntime
from jarvis_browser_contracts.errors import BrowserError, BrowserErrorCode
from jarvis_browser_contracts.models import (
    BrowserSession,
    BrowserSessionStatus,
    FindMatch,
    NavigationRequest,
    WebDocument,
    WebPageRef,
)

ValidateUrlFn = Callable[[str], bool]


class PlaywrightBrowserBackend:
    """Playwright Chromium backend. Sole module that imports playwright.async_api."""

    def __init__(
        self,
        repo_root: Path,
        *,
        runtime: PlaywrightRuntime | None = None,
        validate_url_fn: ValidateUrlFn | None = None,
        headless: bool = True,
    ) -> None:
        self.repo_root = Path(repo_root).resolve()
        self.runtime = runtime or PlaywrightRuntime(self.repo_root)
        self.validate_url_fn = validate_url_fn
        self.headless = headless
        self.used_personal_profile = False
        self._playwright: Any = None
        self._browser: Any = None
        self._session_state: dict[str, dict[str, Any]] = {}
        self._started = False

    async def status(self) -> dict[str, Any]:
        st = self.runtime.status()
        st.update(
            {
                "backend": "playwright",
                "used_personal_profile": self.used_personal_profile,
                "started": self._started,
            }
        )
        return st

    async def _ensure_browser(self) -> Any:
        if self._browser is not None:
            return self._browser

        self.runtime.verify()
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(self.runtime.browsers_path)
        # Scrub secrets around Playwright driver start only.
        with scrub_process_env_secrets():
            from playwright.async_api import async_playwright

            self._playwright = await async_playwright().start()

        # Chromium only — never channel=chrome / msedge / personal profiles.
        # downloads_path belongs on launch(), not new_context().
        self._browser = await self._playwright.chromium.launch(
            headless=self.headless,
            downloads_path=str(
                self.repo_root / "data" / "runtime" / "browser" / "downloads" / "_browser"
            ),
        )
        self._started = True
        self.used_personal_profile = False
        return self._browser

    def _session_bucket(self, session: BrowserSession) -> dict[str, Any]:
        bucket = self._session_state.get(session.session_id)
        if bucket is None:
            bucket = {"contexts": [], "pages": [], "docs": [], "request_count": 0}
            self._session_state[session.session_id] = bucket
        return bucket

    @staticmethod
    def _attach_dialog_handler(target: Any) -> None:
        async def _on_dialog(dialog: Any) -> None:
            # alert → dismiss; confirm → False (dismiss); prompt → dismiss empty
            await dialog.dismiss()

        target.on("dialog", _on_dialog)

    async def navigate(
        self,
        request: NavigationRequest,
        *,
        session: BrowserSession,
    ) -> WebDocument:
        if session.status != BrowserSessionStatus.ACTIVE:
            raise BrowserError(BrowserErrorCode.SESSION_NOT_FOUND, "session not active")
        if self.validate_url_fn is not None and not self.validate_url_fn(request.url):
            raise BrowserError(
                BrowserErrorCode.NAVIGATION_SCHEME_DENIED,
                f"url denied by policy: {request.url}",
            )

        browser = await self._ensure_browser()
        bucket = self._session_bucket(session)
        qdir = quarantine_dir(self.repo_root, session.session_id)

        context = await browser.new_context(
            accept_downloads=True,
            permissions=[],
            ignore_https_errors=False,
            java_script_enabled=True,
            # Intentionally no storage_state — ephemeral only.
        )
        try:
            await context.set_default_timeout(float(request.timeout_ms))
        except Exception:
            pass
        bucket["contexts"].append(context)
        bucket["downloads_path"] = str(qdir)
        self._attach_dialog_handler(context)

        async def _route_handler(route: Any) -> None:
            bucket["request_count"] = int(bucket.get("request_count") or 0) + 1
            req_url = route.request.url
            scheme = (req_url.split(":", 1)[0] or "").lower()
            # Subresources may use data:/blob:; only enforce NavigationPolicy on http(s).
            if scheme in {"http", "https"}:
                if self.validate_url_fn is not None and not self.validate_url_fn(req_url):
                    await route.abort()
                    return
            elif scheme in {"file", "ftp", "javascript"}:
                await route.abort()
                return
            await route.continue_()

        await context.route("**/*", _route_handler)
        page = await context.new_page()
        bucket["pages"].append(page)
        self._attach_dialog_handler(page)

        timeout = float(request.timeout_ms)
        try:
            response = await page.goto(
                request.url,
                timeout=timeout,
                wait_until="domcontentloaded",
            )
        except Exception as exc:
            await self._safe_close_context(context)
            raise BrowserError(
                BrowserErrorCode.NETWORK_UNAVAILABLE,
                f"navigation failed: {exc}",
            ) from exc

        status_code = response.status if response is not None else None
        final_url = page.url or request.url
        redirect_count = 0
        if response is not None:
            try:
                req = response.request
                while getattr(req, "redirected_from", None) is not None:
                    redirect_count += 1
                    req = req.redirected_from
            except Exception:
                redirect_count = 0

        if self.validate_url_fn is not None and not self.validate_url_fn(final_url):
            await self._safe_close_context(context)
            raise BrowserError(
                BrowserErrorCode.NAVIGATION_REDIRECT_DENIED,
                f"final url denied: {final_url}",
            )

        try:
            payload = await page.evaluate(EXTRACT_DOCUMENT_JS)
        except Exception as exc:
            await self._safe_close_context(context)
            raise BrowserError(
                BrowserErrorCode.EXTRACTION_FAILED,
                f"extraction failed: {exc}",
            ) from exc

        if not isinstance(payload, dict):
            await self._safe_close_context(context)
            raise BrowserError(
                BrowserErrorCode.EXTRACTION_FAILED,
                "extractor returned non-object",
            )

        doc = document_from_extract_payload(
            payload,
            url=request.url,
            final_url=final_url,
            status_code=status_code,
            redirect_count=redirect_count,
        )
        bucket["docs"].append(doc)
        try:
            setattr(session, "current_docs", bucket["docs"])
        except Exception:
            session.__dict__["current_docs"] = bucket["docs"]  # type: ignore[attr-defined]

        session.current_page_id = doc.page.page_id
        session.page_count = len(bucket["docs"])
        session.navigation_count += 1
        # Never call context.storage_state().
        return doc

    async def find_in_page(
        self,
        *,
        session: BrowserSession,
        query: str,
        max_matches: int = 20,
    ) -> list[FindMatch]:
        bucket = self._session_state.get(session.session_id) or {}
        docs: list[WebDocument] = bucket.get("docs") or []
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
                    FindMatch(
                        text=text[found : found + len(query)],
                        context=text[start:end],
                        index=idx,
                    )
                )
                idx += 1
                pos = found + max(1, len(q))
        return matches

    async def list_tabs(self, *, session: BrowserSession) -> list[WebPageRef]:
        bucket = self._session_state.get(session.session_id) or {}
        docs: list[WebDocument] = bucket.get("docs") or []
        return [d.page for d in docs]

    async def close_session(self, *, session: BrowserSession) -> None:
        bucket = self._session_state.pop(session.session_id, None)
        if bucket:
            for ctx in list(bucket.get("contexts") or []):
                await self._safe_close_context(ctx)
        session.status = BrowserSessionStatus.CLOSED
        session.current_page_id = None

    async def shutdown(self) -> None:
        for sid in list(self._session_state):
            bucket = self._session_state.pop(sid, None)
            if not bucket:
                continue
            for ctx in list(bucket.get("contexts") or []):
                await self._safe_close_context(ctx)
        if self._browser is not None:
            try:
                await self._browser.close()
            except Exception:
                pass
            self._browser = None
        if self._playwright is not None:
            try:
                await self._playwright.stop()
            except Exception:
                pass
            self._playwright = None
        self._started = False

    @staticmethod
    async def _safe_close_context(context: Any) -> None:
        try:
            await context.close()
        except Exception:
            pass
