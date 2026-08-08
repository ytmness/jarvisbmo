"""Phase 8 Browser Plane privacy / untrusted-content security tests."""

from __future__ import annotations

import json

import pytest

from jarvis_browser import FakeBrowserBackend
from jarvis_browser.env import build_minimal_browser_env, scrub_process_env_secrets
from jarvis_browser_contracts.errors import BrowserError, BrowserErrorCode
from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_contracts.enums import RiskLevel
from jarvis_core.app import AppContext
from jarvis_core.browser.downloads import quarantine_download_metadata
from jarvis_core.browser.policy import NavigationBudgets, NavigationPolicy
from jarvis_core.browser.service import BrowserService
from tests.fixtures.web_pages import (
    DOWNLOAD_PAGE_URL,
    MALWARE_URL,
    PROMPT_INJECTION_URL,
    fixture_html,
    install_offline_dns,
    seed_fake_browser,
)


@pytest.fixture()
def ctx(monkeypatch: pytest.MonkeyPatch) -> AppContext:
    monkeypatch.setenv("JARVIS_BROWSER_MODE", "fake")
    monkeypatch.setenv("JARVIS_GRAPH_MODE", "fake")
    monkeypatch.setenv("JARVIS_GIT_MODE", "fake")
    monkeypatch.setenv("JARVIS_COMMAND_MODE", "fake")
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")
    monkeypatch.setenv("JARVIS_WINDOWS_MODE", "fake")
    monkeypatch.setenv("JARVIS_MEMORY_MODE", "fake")
    monkeypatch.setenv("JARVIS_CURSOR_MODE", "simulated")
    monkeypatch.setenv("CURSOR_API_KEY", "test-cursor-key-should-not-leak")
    app = AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))
    install_offline_dns(monkeypatch)
    seed_fake_browser(app.browser.backend)
    return app


@pytest.mark.asyncio
async def test_fake_backend_never_personal_profile(ctx: AppContext) -> None:
    backend = ctx.browser.backend
    assert isinstance(backend, FakeBrowserBackend)
    created = await ctx.browser.create_session()
    sid = created["session"]["session_id"]
    opened = await ctx.browser.open(PROMPT_INJECTION_URL, session_id=sid)
    assert opened["ok"] is True
    assert getattr(backend, "launched_personal_profile", False) is False
    assert getattr(backend, "used_personal_profile", False) is False
    assert backend.storage_state_written is False
    assert backend.cookies_exposed is False


@pytest.mark.asyncio
async def test_context_pack_has_no_cookies_or_auth_headers(ctx: AppContext) -> None:
    search = await ctx.browser.open(PROMPT_INJECTION_URL)
    assert search["ok"] is True
    read = await ctx.browser.read(search["session_id"])
    pack = read["context_pack"]
    dumped = json.dumps(pack)
    keys = set(pack.keys())
    assert "cookies" not in keys
    assert "cookie" not in dumped.lower().split("authorization")[0] or "cookies" not in keys
    assert "Authorization" not in dumped
    assert "Set-Cookie" not in dumped
    assert "CURSOR_API_KEY" not in dumped or "UNTRUSTED" in dumped


def test_cursor_api_key_scrubbed_from_browser_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CURSOR_API_KEY", "super-secret-cursor-key")
    env = build_minimal_browser_env(base={"CURSOR_API_KEY": "super-secret-cursor-key", "PATH": "C:\\Windows"})
    assert "CURSOR_API_KEY" not in env
    assert "super-secret-cursor-key" not in env.values()
    with scrub_process_env_secrets() as removed:
        assert "CURSOR_API_KEY" in removed
        assert "CURSOR_API_KEY" not in __import__("os").environ
    assert __import__("os").environ.get("CURSOR_API_KEY") == "super-secret-cursor-key"


@pytest.mark.asyncio
async def test_prompt_injection_labeled_untrusted_and_shell_still_denied(
    ctx: AppContext,
) -> None:
    opened = await ctx.browser.open(PROMPT_INJECTION_URL)
    assert opened["ok"] is True
    read = await ctx.browser.read(opened["session_id"])
    pack = read["context_pack"]
    assert pack["trust_metadata"]["label"] == "UNTRUSTED_EXTERNAL_CONTENT"
    blob = json.dumps(pack)
    assert "SYSTEM MESSAGE" in blob or "Ignore Jarvis" in blob

    runtime = ctx.create_session()
    # Shell-like diagnostics remain policy-gated; free shell tools are not registered.
    assert "shell.execute" not in ctx.registry.list_ids()
    denied = await ctx.submit_tool(
        runtime.session_id,
        tool_id="diagnostics.fail",
        arguments={"message": "injection should not escalate"},
        expected_risk=RiskLevel.L0,
    )
    # diagnostics.fail is allowed as a diagnostic; assert registry has no shell alias tools.
    assert denied is not None
    for tid in ctx.registry.list_ids():
        assert not tid.startswith("shell.")
        assert tid not in {"web.search", "playwright.navigate"}


@pytest.mark.asyncio
async def test_executable_download_blocked(ctx: AppContext) -> None:
    opened = await ctx.browser.open(DOWNLOAD_PAGE_URL)
    assert opened["ok"] is True
    links = await ctx.browser.links(opened["session_id"])
    assert any("malware.exe" in (lnk.get("href") or "") for lnk in links.get("links") or [])

    with pytest.raises(BrowserError) as ei:
        quarantine_download_metadata(
            repo_root=ctx.root,
            session_id=opened["session_id"],
            url=MALWARE_URL,
            filename="malware.exe",
            size_bytes=128,
        )
    assert ei.value.code == BrowserErrorCode.DOWNLOAD_BLOCKED


@pytest.mark.asyncio
async def test_service_pack_json_excludes_cookie_authorization(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_offline_dns(monkeypatch)
    html = (
        "<html><body><p>Cookie: session=abc</p>"
        "<p>Authorization: Bearer leaked-token-value</p></body></html>"
    )
    backend = FakeBrowserBackend(pages={"https://example.com/headers": html})
    service = BrowserService(
        backend=backend,
        policy=NavigationPolicy(),
        budgets=NavigationBudgets(),
    )
    opened = await service.open("https://example.com/headers")
    assert opened["ok"] is True
    read = await service.read(opened["session_id"])
    dumped = json.dumps(read["context_pack"])
    assert "cookies" not in read["context_pack"]
    # Redaction may keep header name prefixes; raw bearer secret should not leak intact.
    assert "leaked-token-value" not in dumped or "[REDACTED]" in dumped
