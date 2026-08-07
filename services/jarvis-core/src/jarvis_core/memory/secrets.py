from __future__ import annotations

import re
from dataclasses import dataclass

from jarvis_memory_contracts.models import MemorySensitivity

# Deterministic local secret patterns. Matches force restricted; never log the value.
PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("private_key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    ("bearer", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9\-._~+/]+=*")),
    ("openai_sk", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("cursor_key", re.compile(r"\bcrsr_[A-Za-z0-9]{16,}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("aws_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("env_secret", re.compile(r"(?i)\b(api[_-]?key|secret|password|token)\s*=\s*['\"]?[^'\"\s]{8,}")),
]


@dataclass
class SecretScanResult:
    matched: bool
    pattern_types: list[str]
    forced_sensitivity: MemorySensitivity | None


def scan_text(text: str) -> SecretScanResult:
    types: list[str] = []
    for name, pat in PATTERNS:
        if pat.search(text or ""):
            types.append(name)
    if types:
        return SecretScanResult(True, types, MemorySensitivity.RESTRICTED)
    return SecretScanResult(False, [], None)
