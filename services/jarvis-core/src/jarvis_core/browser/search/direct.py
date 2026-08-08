from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import quote_plus

from jarvis_browser_contracts.models import KnowledgeTarget


@dataclass(frozen=True)
class DirectSourceHit:
    urls: list[str]
    target: KnowledgeTarget
    label: str = ""


_PACKAGE_PATTERNS: list[tuple[re.Pattern[str], str, list[str], KnowledgeTarget]] = [
    (
        re.compile(r"\bplaywright\b", re.I),
        "playwright",
        [
            "https://pypi.org/project/playwright/",
            "https://playwright.dev/python/docs/intro",
        ],
        KnowledgeTarget.PACKAGE,
    ),
    (
        re.compile(r"\bfastapi\b", re.I),
        "fastapi",
        [
            "https://pypi.org/project/fastapi/",
            "https://fastapi.tiangolo.com/",
        ],
        KnowledgeTarget.PACKAGE,
    ),
    (
        re.compile(r"\bgraphify\b", re.I),
        "graphify",
        [
            "https://pypi.org/project/graphify/",
            "https://pypi.org/project/graphifyz/",
        ],
        KnowledgeTarget.PACKAGE,
    ),
    (
        re.compile(r"\b(python\s+docs?|docs\.python|python\.org)\b", re.I),
        "python",
        [
            "https://docs.python.org/3/",
            "https://www.python.org/",
        ],
        KnowledgeTarget.DOCUMENTATION,
    ),
    (
        re.compile(r"\bpydantic\b", re.I),
        "pydantic",
        [
            "https://pypi.org/project/pydantic/",
            "https://docs.pydantic.dev/",
        ],
        KnowledgeTarget.PACKAGE,
    ),
]


class DirectSourceResolver:
    """Map well-known package/doc queries to authoritative URLs."""

    def resolve(self, query: str) -> DirectSourceHit | None:
        q = (query or "").strip()
        if not q:
            return None
        for pattern, label, urls, target in _PACKAGE_PATTERNS:
            if pattern.search(q):
                return DirectSourceHit(urls=list(urls), target=target, label=label)
        # Generic "pypi <package>" heuristic.
        m = re.search(r"\bpypi\s+([a-zA-Z0-9_.-]+)\b", q, re.I)
        if m:
            name = m.group(1)
            return DirectSourceHit(
                urls=[f"https://pypi.org/project/{quote_plus(name)}/"],
                target=KnowledgeTarget.PACKAGE,
                label=name,
            )
        if re.search(r"\bgithub\.com/[\w.-]+/[\w.-]+\b", q, re.I):
            return DirectSourceHit(
                urls=[f"https://{re.search(r'github\.com/[\w.-]+/[\w.-]+', q, re.I).group(0)}"],  # type: ignore[union-attr]
                target=KnowledgeTarget.REPOSITORY,
                label="github",
            )
        return None
