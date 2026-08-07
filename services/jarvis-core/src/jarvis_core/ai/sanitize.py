from __future__ import annotations

from typing import Any

DROP = {
    "api_key",
    "apikey",
    "token",
    "authorization",
    "cookie",
    "credential",
    "secret",
    "password",
    "prompt",
    "response",
    "text",
    "message",
    "content",
    "transcript",
    "thinking",
}


def sanitize_for_provider(payload: dict[str, Any]) -> dict[str, Any]:
    return _drop(payload)


def sanitize_tool_result(result: dict[str, Any] | None) -> dict[str, Any]:
    if not result:
        return {}
    return _drop(result)


def _drop(obj: Any) -> Any:
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k.lower() in DROP or "api_key" in k.lower() or "secret" in k.lower():
                continue
            out[k] = _drop(v)
        return out
    if isinstance(obj, list):
        return [_drop(v) for v in obj]
    if isinstance(obj, str) and obj.startswith("crsr_"):
        return "[REDACTED]"
    return obj
