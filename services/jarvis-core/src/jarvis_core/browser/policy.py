from __future__ import annotations

import hashlib
import ipaddress
import socket
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

import yaml

from jarvis_browser_contracts.errors import BrowserErrorCode

DENIED_SCHEMES = frozenset(
    {
        "file",
        "ftp",
        "data",
        "javascript",
        "blob",
        "chrome",
        "edge",
        "about",
        "devtools",
        "view-source",
    }
)

DEFAULT_ALLOWED_SCHEMES = ("http", "https")
DEFAULT_ALLOWED_PORTS = (80, 443)

# Entire domains blocked for authenticated browsing.
AUTH_BLOCKED_HOSTS = frozenset(
    {
        "gmail.com",
        "mail.google.com",
        "accounts.google.com",
        "login.live.com",
    }
)

AUTH_LOGIN_PATH_MARKERS = (
    "/login",
    "/signin",
    "/sign-in",
    "/auth",
    "/oauth",
    "/sso",
    "/accounts/login",
)


@dataclass
class NavigationBudgets:
    max_pages_per_session: int = 5
    max_navigations_per_session: int = 20
    max_redirects: int = 5
    max_page_bytes: int = 2_000_000
    max_extracted_chars: int = 50_000
    max_context_chars: int = 8000
    navigation_timeout_ms: int = 20_000
    page_load_timeout_ms: int = 20_000
    allowed_ports: list[int] = field(default_factory=lambda: list(DEFAULT_ALLOWED_PORTS))
    allowed_schemes: list[str] = field(default_factory=lambda: list(DEFAULT_ALLOWED_SCHEMES))
    download_executable_extensions: list[str] = field(
        default_factory=lambda: [".exe", ".msi", ".ps1", ".bat", ".cmd", ".scr", ".dll"]
    )

    @classmethod
    def load(cls, path: Path | str | None = None) -> NavigationBudgets:
        if path is None:
            return cls()
        p = Path(path)
        if not p.is_file():
            return cls()
        raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict):
            return cls()
        return cls(
            max_pages_per_session=int(raw.get("max_pages_per_session", 5)),
            max_navigations_per_session=int(raw.get("max_navigations_per_session", 20)),
            max_redirects=int(raw.get("max_redirects", 5)),
            max_page_bytes=int(raw.get("max_page_bytes", 2_000_000)),
            max_extracted_chars=int(raw.get("max_extracted_chars", 50_000)),
            max_context_chars=int(raw.get("max_context_chars", 8000)),
            navigation_timeout_ms=int(raw.get("navigation_timeout_ms", 20_000)),
            page_load_timeout_ms=int(raw.get("page_load_timeout_ms", 20_000)),
            allowed_ports=[int(x) for x in (raw.get("allowed_ports") or list(DEFAULT_ALLOWED_PORTS))],
            allowed_schemes=[
                str(x).lower()
                for x in (raw.get("allowed_schemes") or list(DEFAULT_ALLOWED_SCHEMES))
            ],
            download_executable_extensions=[
                str(x).lower() if str(x).startswith(".") else f".{x}".lower()
                for x in (
                    raw.get("download_executable_extensions")
                    or [".exe", ".msi", ".ps1", ".bat", ".cmd", ".scr", ".dll"]
                )
            ],
        )


@dataclass
class NavigationDecision:
    allowed: bool
    code: str = ""
    message: str = ""
    sanitized_url: str = ""
    url_hash: str = ""
    origin: str = ""
    host: str = ""
    port: int | None = None
    resolved_ips: list[str] = field(default_factory=list)
    credentials_redacted: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "allowed": self.allowed,
            "code": self.code,
            "message": self.message,
            "sanitized_url": self.sanitized_url,
            "url_hash": self.url_hash,
            "origin": self.origin,
            "host": self.host,
            "port": self.port,
            "resolved_ips": list(self.resolved_ips),
            "credentials_redacted": self.credentials_redacted,
        }


def hash_url(url: str) -> str:
    """SHA-256 of the normalized URL without fragment."""
    parsed = urlparse((url or "").strip())
    # Drop fragment; keep query for identity (policy may redact elsewhere).
    normalized = urlunparse(
        (
            (parsed.scheme or "").lower(),
            (parsed.netloc or "").lower(),
            parsed.path or "",
            parsed.params,
            parsed.query,
            "",
        )
    )
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def is_private_ip(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip.strip())
    except ValueError:
        return True
    if addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_multicast:
        return True
    if addr.is_reserved or addr.is_unspecified:
        return True
    # Explicit coverage for metadata/APIPA already via link_local; 0/8 via unspecified for ::
    # IPv4 0.0.0.0/8
    if isinstance(addr, ipaddress.IPv4Address):
        if int(addr) >> 24 == 0:
            return True
        # 169.254.0.0/16 link-local already covered
    if isinstance(addr, ipaddress.IPv6Address):
        # fc00::/7 unique local
        if (int(addr) >> 121) == 0b1111110:
            return True
        # fe80::/10 already link_local
    return False


def resolve_host(hostname: str) -> list[str]:
    host = (hostname or "").strip().strip("[]")
    if not host:
        return []
    # Literal IP
    try:
        ipaddress.ip_address(host)
        return [host]
    except ValueError:
        pass
    ips: list[str] = []
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return []
    for info in infos:
        sockaddr = info[4]
        if sockaddr:
            ips.append(str(sockaddr[0]))
    # Stable unique order
    seen: set[str] = set()
    out: list[str] = []
    for ip in ips:
        if ip not in seen:
            seen.add(ip)
            out.append(ip)
    return out


def _host_without_port(netloc: str) -> str:
    if not netloc:
        return ""
    if "@" in netloc:
        netloc = netloc.rsplit("@", 1)[-1]
    if netloc.startswith("["):
        end = netloc.find("]")
        if end != -1:
            return netloc[1:end].lower()
    if ":" in netloc:
        return netloc.rsplit(":", 1)[0].lower()
    return netloc.lower()


def _effective_port(scheme: str, port: int | None) -> int | None:
    if port is not None:
        return port
    if scheme == "http":
        return 80
    if scheme == "https":
        return 443
    return None


def _is_auth_destination(host: str, path: str) -> bool:
    h = (host or "").lower().rstrip(".")
    if h in AUTH_BLOCKED_HOSTS or h.endswith(".gmail.com"):
        return True
    # login.live.com already in AUTH_BLOCKED_HOSTS
    path_l = (path or "").lower()
    if any(marker in path_l for marker in AUTH_LOGIN_PATH_MARKERS):
        if h.endswith(".google.com") or h.endswith(".live.com") or h.endswith(".microsoft.com"):
            return True
    return False


class NavigationPolicy:
    def __init__(self, budgets: NavigationBudgets | None = None) -> None:
        self.budgets = budgets or NavigationBudgets()

    def evaluate(self, url: str, *, redirect_depth: int = 0) -> NavigationDecision:
        raw = (url or "").strip()
        if not raw:
            return NavigationDecision(
                allowed=False,
                code=BrowserErrorCode.INVALID_ARGUMENT.value,
                message="empty url",
            )

        if redirect_depth > int(self.budgets.max_redirects):
            return NavigationDecision(
                allowed=False,
                code=BrowserErrorCode.NAVIGATION_REDIRECT_DENIED.value,
                message="redirect budget exceeded",
                sanitized_url=raw,
                url_hash=hash_url(raw),
            )

        parsed = urlparse(raw)
        scheme = (parsed.scheme or "").lower()
        if not scheme:
            return NavigationDecision(
                allowed=False,
                code=BrowserErrorCode.NAVIGATION_SCHEME_DENIED.value,
                message="missing url scheme",
            )
        if scheme in DENIED_SCHEMES or scheme not in {
            s.lower() for s in self.budgets.allowed_schemes
        }:
            return NavigationDecision(
                allowed=False,
                code=BrowserErrorCode.NAVIGATION_SCHEME_DENIED.value,
                message=f"scheme denied: {scheme}",
            )

        credentials_redacted = bool(parsed.username or parsed.password)
        host = _host_without_port(parsed.netloc)
        if not host:
            return NavigationDecision(
                allowed=False,
                code=BrowserErrorCode.INVALID_ARGUMENT.value,
                message="missing host",
            )

        port = _effective_port(scheme, parsed.port)
        allowed_ports = {int(p) for p in self.budgets.allowed_ports}
        if port is None or port not in allowed_ports:
            return NavigationDecision(
                allowed=False,
                code=BrowserErrorCode.NAVIGATION_PORT_DENIED.value,
                message=f"port denied: {port}",
                host=host,
                port=port,
            )

        # Rebuild sanitized URL without userinfo / fragment.
        netloc = host if port in (80, 443) and (
            (scheme == "http" and port == 80) or (scheme == "https" and port == 443)
        ) else f"{host}:{port}"
        # Preserve non-default ports always.
        if parsed.port is not None and parsed.port not in (80, 443):
            netloc = f"{host}:{parsed.port}"
        elif (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
            netloc = host
        else:
            netloc = f"{host}:{port}"

        sanitized = urlunparse((scheme, netloc, parsed.path or "", parsed.params, parsed.query, ""))
        origin = f"{scheme}://{netloc}"
        uh = hash_url(sanitized)

        if host == "localhost" or host.endswith(".local"):
            return NavigationDecision(
                allowed=False,
                code=BrowserErrorCode.NAVIGATION_PRIVATE_ADDRESS_DENIED.value,
                message="localhost / .local denied",
                sanitized_url=sanitized,
                url_hash=uh,
                origin=origin,
                host=host,
                port=port,
                credentials_redacted=credentials_redacted,
            )

        if _is_auth_destination(host, parsed.path or ""):
            return NavigationDecision(
                allowed=False,
                code=BrowserErrorCode.AUTHENTICATED_BROWSER_UNSUPPORTED.value,
                message=f"authenticated browsing unsupported for {host}",
                sanitized_url=sanitized,
                url_hash=uh,
                origin=origin,
                host=host,
                port=port,
                credentials_redacted=credentials_redacted,
            )

        ips = resolve_host(host)
        if not ips:
            return NavigationDecision(
                allowed=False,
                code=BrowserErrorCode.NETWORK_UNAVAILABLE.value,
                message=f"dns resolution failed for {host}",
                sanitized_url=sanitized,
                url_hash=uh,
                origin=origin,
                host=host,
                port=port,
                credentials_redacted=credentials_redacted,
            )

        private_hit = next((ip for ip in ips if is_private_ip(ip)), None)
        if private_hit is not None:
            return NavigationDecision(
                allowed=False,
                code=BrowserErrorCode.NAVIGATION_PRIVATE_ADDRESS_DENIED.value,
                message=f"private address denied: {private_hit}",
                sanitized_url=sanitized,
                url_hash=uh,
                origin=origin,
                host=host,
                port=port,
                resolved_ips=ips,
                credentials_redacted=credentials_redacted,
            )

        return NavigationDecision(
            allowed=True,
            code="",
            message="ok" if not credentials_redacted else "credentials redacted from url",
            sanitized_url=sanitized,
            url_hash=uh,
            origin=origin,
            host=host,
            port=port,
            resolved_ips=ips,
            credentials_redacted=credentials_redacted,
        )


class FakeNavigationPolicy(NavigationPolicy):
    """Test-only policy that may permit fixture hosts / loopback."""

    def __init__(
        self,
        *,
        allow_hosts: set[str] | None = None,
        allow_private: bool = False,
        budgets: NavigationBudgets | None = None,
    ) -> None:
        super().__init__(budgets=budgets)
        self.allow_hosts = {h.lower() for h in (allow_hosts or set())}
        self.allow_private = allow_private

    def evaluate(self, url: str, *, redirect_depth: int = 0) -> NavigationDecision:
        raw = (url or "").strip()
        parsed = urlparse(raw)
        scheme = (parsed.scheme or "").lower()
        host = _host_without_port(parsed.netloc)

        # Still deny non-http(s) and denied schemes.
        if scheme in DENIED_SCHEMES or scheme not in {
            s.lower() for s in self.budgets.allowed_schemes
        }:
            return NavigationDecision(
                allowed=False,
                code=BrowserErrorCode.NAVIGATION_SCHEME_DENIED.value,
                message=f"scheme denied: {scheme}",
            )

        port = _effective_port(scheme, parsed.port)
        allowed_ports = {int(p) for p in self.budgets.allowed_ports}
        if port is None or port not in allowed_ports:
            # Fixture servers often use ephemeral ports — allow when private override.
            if not (self.allow_private and host in self.allow_hosts | {"127.0.0.1", "localhost"}):
                return NavigationDecision(
                    allowed=False,
                    code=BrowserErrorCode.NAVIGATION_PORT_DENIED.value,
                    message=f"port denied: {port}",
                    host=host,
                    port=port,
                )

        credentials_redacted = bool(parsed.username or parsed.password)
        netloc = parsed.netloc.split("@")[-1] if parsed.netloc else host
        sanitized = urlunparse(
            (scheme, netloc, parsed.path or "", parsed.params, parsed.query, "")
        )
        origin = f"{scheme}://{netloc}" if scheme and netloc else ""
        uh = hash_url(sanitized)

        host_l = host.lower()
        allowed_by_host = host_l in self.allow_hosts or (
            self.allow_private and host_l in {"127.0.0.1", "localhost", "::1"}
        )
        if allowed_by_host:
            ips = resolve_host(host) if host else []
            if not self.allow_private:
                private_hit = next((ip for ip in ips if is_private_ip(ip)), None)
                if private_hit is not None:
                    return NavigationDecision(
                        allowed=False,
                        code=BrowserErrorCode.NAVIGATION_PRIVATE_ADDRESS_DENIED.value,
                        message=f"private address denied: {private_hit}",
                        sanitized_url=sanitized,
                        url_hash=uh,
                        origin=origin,
                        host=host,
                        port=port,
                        resolved_ips=ips,
                        credentials_redacted=credentials_redacted,
                    )
            return NavigationDecision(
                allowed=True,
                code="",
                message="fake policy allow",
                sanitized_url=sanitized,
                url_hash=uh,
                origin=origin,
                host=host,
                port=port,
                resolved_ips=ips if host else [],
                credentials_redacted=credentials_redacted,
            )

        return super().evaluate(url, redirect_depth=redirect_depth)
