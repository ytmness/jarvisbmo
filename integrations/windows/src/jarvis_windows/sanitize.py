from __future__ import annotations

import hashlib
import re

SENSITIVE_NAME_RE = re.compile(
    r"(password|passwd|credential|secure|pin|ssn|credit.?card|cvv)",
    re.IGNORECASE,
)


def sanitize_title(title: str, *, max_len: int = 80) -> str:
    cleaned = (title or "").replace("\n", " ").strip()
    if len(cleaned) > max_len:
        cleaned = cleaned[: max_len - 1] + "…"
    return cleaned


def title_hash(title: str) -> str:
    return "sha256:" + hashlib.sha256((title or "").encode("utf-8")).hexdigest()[:16]


def is_sensitive_control(
    *,
    is_password: bool,
    name: str | None,
    control_type: str | None,
    automation_id: str | None = None,
) -> bool:
    if is_password:
        return True
    blob = " ".join(x for x in (name, automation_id, control_type) if x)
    return bool(SENSITIVE_NAME_RE.search(blob))


def redact_element_name(name: str | None, sensitive: bool) -> str | None:
    if sensitive:
        return None
    if not name:
        return name
    if len(name) > 120:
        return name[:119] + "…"
    return name
