"""Browser Plane (Phase 8) — isolated web intelligence."""

from jarvis_core.browser.context import WebContextBuilder
from jarvis_core.browser.policy import FakeNavigationPolicy, NavigationPolicy
from jarvis_core.browser.service import BrowserService
from jarvis_core.browser.tools import build_browser_registry

__all__ = [
    "BrowserService",
    "FakeNavigationPolicy",
    "NavigationPolicy",
    "WebContextBuilder",
    "build_browser_registry",
]
