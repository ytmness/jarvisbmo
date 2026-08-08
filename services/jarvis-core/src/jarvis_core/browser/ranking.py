from __future__ import annotations

from urllib.parse import urlparse

from jarvis_browser_contracts.models import SourceTier

_TIER_A_HOSTS = frozenset(
    {
        "pypi.org",
        "python.org",
        "docs.python.org",
        "readthedocs.io",
        "github.com",
        "microsoft.com",
        "learn.microsoft.com",
        "playwright.dev",
        "developer.mozilla.org",
        "w3.org",
        "www.w3.org",
        "rfc-editor.org",
        "www.rfc-editor.org",
        "www.python.org",
        "www.pypi.org",
    }
)

_TIER_B_HOSTS = frozenset(
    {
        "stackoverflow.com",
        "www.stackoverflow.com",
        "stackexchange.com",
        "medium.com",
        "www.medium.com",
        "dev.to",
        "www.dev.to",
        "nytimes.com",
        "www.nytimes.com",
        "bbc.com",
        "www.bbc.com",
        "reuters.com",
        "www.reuters.com",
        "theverge.com",
        "www.theverge.com",
        "arstechnica.com",
        "www.arstechnica.com",
    }
)

_TIER_C_MARKERS = (
    "blog.",
    "blogs.",
    ".blog.",
    "community.",
    "forum.",
    "discourse.",
    "substack.com",
    "hashnode.",
    "wordpress.",
    "blogspot.",
)


def _host(url: str) -> str:
    try:
        return (urlparse(url).hostname or "").lower().rstrip(".")
    except Exception:
        return ""


def domain_tier(url: str) -> SourceTier:
    host = _host(url)
    if not host:
        return SourceTier.D

    if host in _TIER_A_HOSTS or host.startswith("docs.") or host.endswith(".readthedocs.io"):
        return SourceTier.A
    if host.endswith(".python.org") or host.endswith(".pypi.org"):
        return SourceTier.A
    if host == "github.com" or host.endswith(".github.io"):
        # Official github.com paths count as A; user pages as C handled below.
        if host == "github.com":
            return SourceTier.A
    if host.endswith(".microsoft.com") or host == "learn.microsoft.com":
        return SourceTier.A

    if host in _TIER_B_HOSTS or host.endswith(".stackexchange.com"):
        return SourceTier.B

    if any(m in host for m in _TIER_C_MARKERS) or host.endswith(".github.io"):
        return SourceTier.C

    return SourceTier.D
