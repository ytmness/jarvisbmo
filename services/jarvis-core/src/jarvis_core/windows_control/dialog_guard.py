"""Unexpected modal/dialog detection for safe desktop actions."""

from __future__ import annotations

import re
from typing import Any

from jarvis_windows_contracts.errors import WindowsErrorCode

_DIALOG_NAME_RE = re.compile(
    r"\b("
    r"save|don'?t\s+save|discard|overwrite|replace|delete|permanently|"
    r"credential|password|sign\s*in|uac|user\s+account\s+control|"
    r"security\s+warning|allow\s+this\s+app|install|"
    r"cancel|yes|no"
    r")\b",
    re.I,
)

_DESTRUCTIVE_RE = re.compile(
    r"\b(save|overwrite|replace|delete|credential|password|uac|security|sign\s*in|install)\b",
    re.I,
)


class DialogGuard:
    """Inspect UIA nodes for unexpected modal dialogs. Never accept automatically."""

    @staticmethod
    def detect(nodes: list[Any]) -> dict[str, Any] | None:
        hits: list[str] = []
        for node in nodes:
            name = getattr(node, "name", None) or (node.get("name") if isinstance(node, dict) else None)
            ctype = getattr(node, "control_type", None) or (
                node.get("control_type") if isinstance(node, dict) else None
            )
            if not name:
                continue
            if _DIALOG_NAME_RE.search(str(name)) and (
                not ctype
                or str(ctype).lower()
                in {"button", "window", "dialog", "pane", "text", "document"}
            ):
                hits.append(str(name))
        destructive = [h for h in hits if _DESTRUCTIVE_RE.search(h)]
        if not destructive:
            return None
        return {
            "error_code": WindowsErrorCode.UNEXPECTED_DIALOG.value,
            "dialog_hints": destructive[:8],
            "message": "Unexpected dialog detected; stopping for user decision.",
        }

    @classmethod
    async def check_window(cls, backend: Any, window: Any) -> dict[str, Any] | None:
        try:
            nodes = await backend.inspect_ui(window, max_depth=3, max_nodes=80)
        except Exception:
            return None
        return cls.detect(nodes)
