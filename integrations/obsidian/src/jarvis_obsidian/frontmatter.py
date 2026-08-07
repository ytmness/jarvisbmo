from __future__ import annotations

import re
from datetime import datetime
from typing import Any

import yaml

from jarvis_memory_contracts.errors import MemoryErrorCode

FRONTMATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n?", re.DOTALL)


class FrontmatterError(Exception):
    def __init__(self, code: MemoryErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def split_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    match = FRONTMATTER_RE.match(text or "")
    if not match:
        return {}, text or ""
    raw = match.group(1)
    try:
        data = yaml.safe_load(raw) or {}
    except yaml.YAMLError as exc:
        raise FrontmatterError(MemoryErrorCode.MEMORY_INVALID_FRONTMATTER, str(exc)) from exc
    if not isinstance(data, dict):
        raise FrontmatterError(MemoryErrorCode.MEMORY_INVALID_FRONTMATTER, "frontmatter must be mapping")
    body = text[match.end() :]
    return data, body


def render_document(meta: dict[str, Any], body: str) -> str:
    cleaned = {k: _serialize(v) for k, v in meta.items() if v is not None}
    dumped = yaml.safe_dump(cleaned, sort_keys=False, allow_unicode=True).strip()
    body = body or ""
    if not body.endswith("\n"):
        body += "\n"
    return f"---\n{dumped}\n---\n\n{body}"


def _serialize(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    return value
