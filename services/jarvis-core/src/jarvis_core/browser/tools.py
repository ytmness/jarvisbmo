from __future__ import annotations

from typing import Any

from jarvis_browser_contracts.errors import BrowserErrorCode
from jarvis_contracts.enums import RiskLevel
from jarvis_tool_sdk.registry import ToolRegistration, ToolRegistry

from jarvis_core.browser.service import BrowserService

_BANNED_KEYS = frozenset(
    {
        "executable_path",
        "js",
        "headers",
        "proxy",
        "channel",
        "user_data_dir",
        "storage_state",
    }
)


def _strip_and_validate(args: dict[str, Any]) -> dict[str, Any] | dict[str, Any]:
    cleaned = dict(args)
    cleaned.pop("_action_id", None)
    for key in _BANNED_KEYS:
        if key in cleaned:
            return {
                "ok": False,
                "error": BrowserErrorCode.INVALID_ARGUMENT.value,
                "message": f"{key} is not allowed",
            }
    return cleaned


def build_browser_registry(service: BrowserService) -> ToolRegistry:
    registry = ToolRegistry()

    async def _search(args: dict[str, Any]) -> dict[str, Any]:
        cleaned = _strip_and_validate(args)
        if cleaned.get("ok") is False:
            return cleaned
        query = str(cleaned.get("query") or "").strip()
        if not query or len(query) > 500:
            return {
                "ok": False,
                "error": BrowserErrorCode.INVALID_ARGUMENT.value,
                "message": "query required (1..500)",
            }
        return await service.search(
            query,
            session_id=cleaned.get("session_id"),
            preferred_domains=list(cleaned.get("preferred_domains") or [])[:8],
            freshness=bool(cleaned.get("freshness") or False),
            max_results=min(8, max(1, int(cleaned.get("max_results") or 8))),
        )

    async def _read(args: dict[str, Any]) -> dict[str, Any]:
        cleaned = _strip_and_validate(args)
        if cleaned.get("ok") is False:
            return cleaned
        sid = str(cleaned.get("session_id") or "")
        if not sid:
            return {
                "ok": False,
                "error": BrowserErrorCode.INVALID_ARGUMENT.value,
                "message": "session_id required",
            }
        max_chars = int(cleaned.get("max_chars") or 8000)
        max_chars = min(20_000, max(256, max_chars))
        return await service.read(
            sid,
            page_id=cleaned.get("page_id"),
            max_chars=max_chars,
        )

    async def _find(args: dict[str, Any]) -> dict[str, Any]:
        cleaned = _strip_and_validate(args)
        if cleaned.get("ok") is False:
            return cleaned
        query = str(cleaned.get("query") or "").strip()
        if not query or len(query) > 200:
            return {
                "ok": False,
                "error": BrowserErrorCode.INVALID_ARGUMENT.value,
                "message": "query required (1..200)",
            }
        sid = str(cleaned.get("session_id") or "")
        if not sid:
            return {
                "ok": False,
                "error": BrowserErrorCode.INVALID_ARGUMENT.value,
                "message": "session_id required",
            }
        return await service.find(
            sid,
            query,
            max_matches=min(50, max(1, int(cleaned.get("max_matches") or 20))),
        )

    async def _open(args: dict[str, Any]) -> dict[str, Any]:
        cleaned = _strip_and_validate(args)
        if cleaned.get("ok") is False:
            return cleaned
        url = str(cleaned.get("url") or "").strip()
        if len(url) < 8 or len(url) > 2048:
            return {
                "ok": False,
                "error": BrowserErrorCode.INVALID_ARGUMENT.value,
                "message": "url required (8..2048)",
            }
        return await service.open(url, session_id=cleaned.get("session_id"))

    registry.register(
        ToolRegistration(
            "browser.search",
            RiskLevel.L0,
            "Discover public web sources and build a WebContextPack",
            _search,
        )
    )
    registry.register(
        ToolRegistration(
            "browser.read",
            RiskLevel.L0,
            "Build a WebContextPack from loaded session pages",
            _read,
        )
    )
    registry.register(
        ToolRegistration(
            "browser.find",
            RiskLevel.L0,
            "Find text in the current browser page",
            _find,
        )
    )
    registry.register(
        ToolRegistration(
            "browser.open",
            RiskLevel.L1,
            "Navigate to a public URL under NavigationPolicy",
            _open,
        )
    )
    return registry
