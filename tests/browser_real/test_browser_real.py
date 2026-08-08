"""Optional online Playwright smoke tests for Phase 8 Browser Plane.

Visited URLs (when runtime is installed):
- https://pypi.org/project/playwright/
- https://playwright.dev/
"""

from __future__ import annotations

from pathlib import Path

import pytest

from jarvis_browser.runtime import PlaywrightRuntime
from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_core.app import AppContext

pytestmark = pytest.mark.browser_real

JARVIS_ROOT = Path(__file__).resolve().parents[2]
PYPI_PLAYWRIGHT = "https://pypi.org/project/playwright/"
PLAYWRIGHT_HOME = "https://playwright.dev/"


def _runtime_ready() -> bool:
    try:
        runtime = PlaywrightRuntime(JARVIS_ROOT)
        return runtime.is_installed()
    except Exception:
        return False


@pytest.fixture()
def ctx(monkeypatch: pytest.MonkeyPatch) -> AppContext:
    if not _runtime_ready():
        pytest.skip("Playwright runtime not installed under data/runtime/tools/playwright-browsers")
    monkeypatch.setenv("JARVIS_BROWSER_MODE", "playwright")
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")
    monkeypatch.setenv("JARVIS_WINDOWS_MODE", "fake")
    monkeypatch.setenv("JARVIS_MEMORY_MODE", "fake")
    monkeypatch.setenv("JARVIS_GRAPH_MODE", "fake")
    monkeypatch.setenv("JARVIS_CURSOR_MODE", "simulated")
    return AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))


@pytest.mark.asyncio
async def test_real_pypi_and_playwright_dev(ctx: AppContext) -> None:
    status = await ctx.browser.runtime_status()
    assert status.get("backend") == "playwright"
    assert status.get("used_personal_profile", False) is False
    assert status.get("personal_profile_used", False) is False

    created = await ctx.browser.create_session("browser_real_smoke")
    sid = created["session"]["session_id"]

    # Public package page
    opened = await ctx.browser.open(PYPI_PLAYWRIGHT, session_id=sid)
    assert opened["ok"] is True, opened
    doc = opened["document"]
    title = (doc.get("title") or "").lower()
    assert "playwright" in title
    read = await ctx.browser.read(sid)
    assert read["ok"] is True
    pack_blob = str(read["context_pack"])
    assert "playwright" in pack_blob.lower()

    found = await ctx.browser.find(sid, "Playwright")
    assert found["ok"] is True
    assert found["count"] >= 1

    links = await ctx.browser.links(sid)
    assert links["ok"] is True

    # Second public docs homepage
    home = await ctx.browser.open(PLAYWRIGHT_HOME, session_id=sid)
    assert home["ok"] is True, home
    home_title = (home["document"].get("title") or "").lower()
    assert "playwright" in home_title

    backend = ctx.browser.backend
    assert getattr(backend, "used_personal_profile", False) is False

    closed = await ctx.browser.close_session(sid)
    assert closed["ok"] is True
    await ctx.browser.backend.shutdown()
