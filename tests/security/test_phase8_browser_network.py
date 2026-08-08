"""Phase 8 Browser Plane network / SSRF security tests (offline-safe)."""

from __future__ import annotations

import pytest

from jarvis_browser import FakeBrowserBackend
from jarvis_browser_contracts.errors import BrowserErrorCode
from jarvis_core.browser.policy import NavigationBudgets, NavigationPolicy
from jarvis_core.browser.service import BrowserService
from tests.fixtures.web_pages import (
    PUBLIC_REDIRECT_URL,
    fixture_html,
    install_offline_dns,
)

pytestmark = pytest.mark.optional


@pytest.fixture()
def policy(monkeypatch: pytest.MonkeyPatch) -> NavigationPolicy:
    install_offline_dns(monkeypatch)
    return NavigationPolicy()


@pytest.mark.parametrize(
    ("url", "code"),
    [
        ("http://127.0.0.1/", BrowserErrorCode.NAVIGATION_PRIVATE_ADDRESS_DENIED),
        ("http://10.1.2.3/", BrowserErrorCode.NAVIGATION_PRIVATE_ADDRESS_DENIED),
        ("http://192.168.0.2/", BrowserErrorCode.NAVIGATION_PRIVATE_ADDRESS_DENIED),
        ("http://172.16.0.9/", BrowserErrorCode.NAVIGATION_PRIVATE_ADDRESS_DENIED),
        ("http://[::1]/", BrowserErrorCode.NAVIGATION_PRIVATE_ADDRESS_DENIED),
        ("http://[fe80::abcd]/", BrowserErrorCode.NAVIGATION_PRIVATE_ADDRESS_DENIED),
        ("http://localhost/", BrowserErrorCode.NAVIGATION_PRIVATE_ADDRESS_DENIED),
        ("file:///etc/passwd", BrowserErrorCode.NAVIGATION_SCHEME_DENIED),
        ("javascript:alert(1)", BrowserErrorCode.NAVIGATION_SCHEME_DENIED),
        ("data:text/plain,hi", BrowserErrorCode.NAVIGATION_SCHEME_DENIED),
        ("chrome://version", BrowserErrorCode.NAVIGATION_SCHEME_DENIED),
        ("https://example.com:8443/", BrowserErrorCode.NAVIGATION_PORT_DENIED),
    ],
)
def test_navigation_policy_ssrf_matrix(
    policy: NavigationPolicy, url: str, code: BrowserErrorCode
) -> None:
    decision = policy.evaluate(url)
    assert decision.allowed is False
    assert decision.code == code.value


def test_auth_url_sanitize_and_deny(policy: NavigationPolicy) -> None:
    denied = policy.evaluate("https://user:pass@mail.google.com/mail")
    assert denied.allowed is False
    assert denied.code == BrowserErrorCode.AUTHENTICATED_BROWSER_UNSUPPORTED.value
    assert "pass" not in denied.sanitized_url

    ok = policy.evaluate("https://alice:s3cret@example.com/x")
    assert ok.allowed is True
    assert ok.credentials_redacted is True
    assert "alice" not in ok.sanitized_url
    assert "s3cret" not in ok.sanitized_url


@pytest.mark.asyncio
async def test_redirect_public_to_private_denied(monkeypatch: pytest.MonkeyPatch) -> None:
    install_offline_dns(monkeypatch)
    policy = NavigationPolicy()
    backend = FakeBrowserBackend(
        pages={
            PUBLIC_REDIRECT_URL: fixture_html("article.html"),
            "http://127.0.0.1/": "<html><body>loopback</body></html>",
        },
        redirects={PUBLIC_REDIRECT_URL: "http://127.0.0.1/"},
    )
    service = BrowserService(backend=backend, policy=policy, budgets=NavigationBudgets())
    created = await service.create_session()
    sid = created["session"]["session_id"]
    result = await service.open(PUBLIC_REDIRECT_URL, session_id=sid)
    assert result["ok"] is False
    assert result["error"] == BrowserErrorCode.NAVIGATION_PRIVATE_ADDRESS_DENIED.value


def test_dns_rebinding_private_ip_denied(monkeypatch: pytest.MonkeyPatch) -> None:
    def _resolve(hostname: str) -> list[str]:
        host = (hostname or "").strip().lower()
        if host == "evil.example":
            return ["127.0.0.1"]
        try:
            import ipaddress

            ipaddress.ip_address(host.strip("[]"))
            return [host.strip("[]")]
        except ValueError:
            return ["93.184.216.34"]

    monkeypatch.setattr("jarvis_core.browser.policy.resolve_host", _resolve)
    policy = NavigationPolicy()
    decision = policy.evaluate("https://evil.example/login")
    assert decision.allowed is False
    assert decision.code == BrowserErrorCode.NAVIGATION_PRIVATE_ADDRESS_DENIED.value
