from __future__ import annotations

from pathlib import Path


def _catalog_text() -> str:
    root = Path(__file__).resolve().parents[2]
    return (root / "docs" / "TOOL_CATALOG.md").read_text(encoding="utf-8")


def test_browser_tools_are_canonical() -> None:
    text = _catalog_text()
    assert "`browser.search`" in text
    assert "`browser.read`" in text
    assert "`browser.find`" in text
    assert "`browser.open`" in text

    search = text[text.find("### 6.16 `browser.search`") : text.find("### 6.17")]
    read = text[text.find("### 6.17 `browser.read`") : text.find("### 6.18")]
    find = text[text.find("### 6.18 `browser.find`") : text.find("### 6.19")]
    open_ = text[text.find("### 6.19 `browser.open`") : text.find("## 7.")]
    assert "**Risk:** L0" in search
    assert "**Risk:** L0" in read
    assert "**Risk:** L0" in find
    assert "**Risk:** L1" in open_
    assert "Sin Playwright MCP" in text


def test_no_browser_alias_tool_ids() -> None:
    text = _catalog_text()
    for banned in (
        "### `web.search`",
        "### `web.read`",
        "### `web.open`",
        "### `playwright.navigate`",
        "### `playwright.search`",
        "### `chrome.open`",
        "### `browser.eval`",
    ):
        assert banned not in text
