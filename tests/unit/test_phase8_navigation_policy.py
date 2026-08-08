"""Unit tests for NavigationPolicy / FakeNavigationPolicy."""

from __future__ import annotations

import pytest

from jarvis_browser_contracts.errors import BrowserErrorCode
from jarvis_core.browser.policy import FakeNavigationPolicy, NavigationPolicy
from tests.fixtures.web_pages import install_offline_dns


@pytest.fixture()
def policy(monkeypatch: pytest.MonkeyPatch) -> NavigationPolicy:
    install_offline_dns(monkeypatch)
    return NavigationPolicy()


def test_allow_https_example(policy: NavigationPolicy) -> None:
    decision = policy.evaluate("https://example.com/path")
    assert decision.allowed is True
    assert decision.sanitized_url.startswith("https://example.com")


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost/",
        "http://127.0.0.1/",
        "http://10.0.0.5/",
        "http://192.168.1.10/",
        "http://172.16.4.2/",
        "http://[::1]/",
        "http://[fe80::1]/",
    ],
)
def test_deny_private_and_loopback(policy: NavigationPolicy, url: str) -> None:
    decision = policy.evaluate(url)
    assert decision.allowed is False
    assert decision.code == BrowserErrorCode.NAVIGATION_PRIVATE_ADDRESS_DENIED.value


@pytest.mark.parametrize(
    "url",
    [
        "file:///C:/Windows/System32",
        "javascript:alert(1)",
        "data:text/html,hi",
        "chrome://settings",
    ],
)
def test_deny_schemes(policy: NavigationPolicy, url: str) -> None:
    decision = policy.evaluate(url)
    assert decision.allowed is False
    assert decision.code == BrowserErrorCode.NAVIGATION_SCHEME_DENIED.value


def test_deny_non_standard_port(policy: NavigationPolicy) -> None:
    decision = policy.evaluate("https://example.com:8443/")
    assert decision.allowed is False
    assert decision.code == BrowserErrorCode.NAVIGATION_PORT_DENIED.value


def test_auth_gmail_unsupported(policy: NavigationPolicy) -> None:
    decision = policy.evaluate("https://mail.google.com/mail/u/0/")
    assert decision.allowed is False
    assert decision.code == BrowserErrorCode.AUTHENTICATED_BROWSER_UNSUPPORTED.value


def test_credentials_stripped_from_sanitized_url(policy: NavigationPolicy) -> None:
    decision = policy.evaluate("https://user:pass@example.com/secret")
    assert decision.allowed is True
    assert decision.credentials_redacted is True
    assert "user" not in decision.sanitized_url
    assert "pass" not in decision.sanitized_url
    assert "@" not in decision.sanitized_url.split("://", 1)[-1].split("/", 1)[0]
    assert decision.sanitized_url.startswith("https://example.com/")


def test_fake_policy_allow_private_loopback() -> None:
    fake = FakeNavigationPolicy(allow_private=True)
    decision = fake.evaluate("http://127.0.0.1:8000/health")
    assert decision.allowed is True
    assert "127.0.0.1" in decision.sanitized_url
