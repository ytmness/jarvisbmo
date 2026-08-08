from __future__ import annotations

from datetime import datetime, timedelta, timezone
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from jarvis_contracts.ids import new_id


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class BrowserSessionMode(StrEnum):
    EPHEMERAL = "ephemeral"
    SESSION = "session"


class BrowserSessionStatus(StrEnum):
    ACTIVE = "active"
    CLOSING = "closing"
    CLOSED = "closed"
    FAILED = "failed"


class KnowledgeTarget(StrEnum):
    PACKAGE = "package"
    DOCUMENTATION = "documentation"
    COMPANY = "company"
    REPOSITORY = "repository"
    GENERAL_WEB = "general_web"
    UNKNOWN = "unknown"


class SourceTier(StrEnum):
    A = "A"
    B = "B"
    C = "C"
    D = "D"


class SearchProviderStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    DEGRADED = "DEGRADED"
    BLOCKED = "BLOCKED"
    UNAVAILABLE = "UNAVAILABLE"


class FragmentType(StrEnum):
    TITLE = "title"
    HEADING = "heading"
    PARAGRAPH = "paragraph"
    LIST_ITEM = "list_item"
    TABLE_TEXT = "table_text"
    CODE_BLOCK = "code_block"
    LINK = "link"
    SNIPPET = "snippet"


class BrowserSession(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(default_factory=lambda: new_id("bs"))
    jarvis_session_id: str | None = None
    mode: BrowserSessionMode = BrowserSessionMode.EPHEMERAL
    created_at: datetime = Field(default_factory=utc_now)
    expires_at: datetime = Field(
        default_factory=lambda: utc_now() + timedelta(minutes=30)
    )
    current_page_id: str | None = None
    page_count: int = 0
    navigation_count: int = 0
    bytes_downloaded: int = 0
    byte_budget: int = 5_000_000
    status: BrowserSessionStatus = BrowserSessionStatus.ACTIVE


class WebPageRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page_id: str = Field(default_factory=lambda: new_id("page"))
    url: str
    normalized_url: str
    origin: str
    title: str = ""
    status_code: int | None = None
    mime_type: str | None = None
    loaded_at: datetime = Field(default_factory=utc_now)
    final_url: str = ""
    redirect_count: int = 0
    url_hash: str = ""


class NavigationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(min_length=1, max_length=2048)
    timeout_ms: int = Field(default=20_000, ge=1000, le=120_000)
    max_redirects: int = Field(default=5, ge=0, le=20)
    expected_content_types: list[str] = Field(default_factory=list)
    request_id: str | None = None
    session_id: str | None = None
    referrer_policy: str = "no-referrer"


class WebLink(BaseModel):
    model_config = ConfigDict(extra="forbid")

    href: str
    text: str = ""
    origin: str = ""


class WebHeading(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: int = Field(ge=1, le=6)
    text: str


class WebBlock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fragment_type: FragmentType
    text: str
    provenance: dict[str, Any] = Field(default_factory=dict)


class WebDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page: WebPageRef
    title: str = ""
    headings: list[WebHeading] = Field(default_factory=list)
    blocks: list[WebBlock] = Field(default_factory=list)
    links: list[WebLink] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    language: str | None = None
    extracted_at: datetime = Field(default_factory=utc_now)
    truncation: bool = False
    provenance: dict[str, Any] = Field(default_factory=dict)


class WebSearchQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=500)
    max_results: int = Field(default=8, ge=1, le=8)
    allowed_providers: list[str] = Field(default_factory=list)
    preferred_domains: list[str] = Field(default_factory=list, max_length=8)
    language: str | None = None
    region: str | None = None
    freshness_required: bool = False
    timeout_ms: int = Field(default=20_000, ge=1000, le=120_000)
    request_id: str | None = None
    session_id: str | None = None


class WebSearchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    url: str
    snippet: str = ""
    origin: str = ""
    rank: int = 0
    provider: str
    retrieved_at: datetime = Field(default_factory=utc_now)
    tier: SourceTier = SourceTier.D


class SearchStrategy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    direct_first: bool = True
    provider_order: list[str] = Field(
        default_factory=lambda: ["duckduckgo_html", "brave_web", "bing_web"]
    )
    max_provider_attempts: int = Field(default=2, ge=1, le=5)
    max_results: int = Field(default=8, ge=1, le=8)
    max_pages_to_open: int = Field(default=4, ge=1, le=8)
    max_search_queries_per_request: int = Field(default=3, ge=1, le=5)
    freshness_required: bool = False
    preferred_domains: list[str] = Field(default_factory=list)
    excluded_domains: list[str] = Field(default_factory=list)
    locale: str | None = None
    min_provider_interval_ms: int = Field(default=2500, ge=500, le=30_000)


class SearchProviderHealth(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str
    status: SearchProviderStatus = SearchProviderStatus.AVAILABLE
    blocked_until: datetime | None = None
    last_error: str | None = None
    last_success_at: datetime | None = None


class WebSnippet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snippet_id: str = Field(default_factory=lambda: new_id("wsnip"))
    page_id: str
    url: str
    page_title: str = ""
    text: str
    fragment_type: FragmentType = FragmentType.PARAGRAPH
    origin: str = ""
    retrieved_at: datetime = Field(default_factory=utc_now)
    tier: SourceTier = SourceTier.D
    trust_label: str = "UNTRUSTED_EXTERNAL_CONTENT"


class WebContextPack(BaseModel):
    model_config = ConfigDict(extra="forbid")

    context_pack_id: str = Field(default_factory=lambda: new_id("wcp"))
    request_id: str | None = None
    pages: list[WebPageRef] = Field(default_factory=list)
    snippets: list[WebSnippet] = Field(default_factory=list)
    urls: list[str] = Field(default_factory=list)
    titles: list[str] = Field(default_factory=list)
    source_locations: list[dict[str, Any]] = Field(default_factory=list)
    total_chars: int = 0
    truncation: bool = False
    redactions: list[str] = Field(default_factory=list)
    trust_metadata: dict[str, Any] = Field(
        default_factory=lambda: {"label": "UNTRUSTED_EXTERNAL_CONTENT"}
    )
    created_at: datetime = Field(default_factory=utc_now)
    expires_at: datetime = Field(
        default_factory=lambda: utc_now() + timedelta(minutes=15)
    )
    retrieved_at: datetime = Field(default_factory=utc_now)


class DownloadRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    download_id: str = Field(default_factory=lambda: new_id("dl"))
    session_id: str
    url: str
    filename: str
    mime_type: str | None = None
    size_bytes: int = 0
    sha256: str = ""
    quarantine_path: str = ""
    blocked: bool = False
    block_reason: str | None = None
    created_at: datetime = Field(default_factory=utc_now)


class FormField(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = ""
    label: str = ""
    input_type: str = "text"
    required: bool = False


class FormFillProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proposal_id: str = Field(default_factory=lambda: new_id("ffp"))
    page_id: str
    fields: list[FormField] = Field(default_factory=list)
    applied: bool = False
    note: str = "F8 preview only; application disabled"


class FindMatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    context: str = ""
    index: int = 0


@runtime_checkable
class BrowserBackend(Protocol):
    async def status(self) -> dict[str, Any]: ...

    async def navigate(
        self,
        request: NavigationRequest,
        *,
        session: BrowserSession,
    ) -> WebDocument: ...

    async def find_in_page(
        self,
        *,
        session: BrowserSession,
        query: str,
        max_matches: int = 20,
    ) -> list[FindMatch]: ...

    async def list_tabs(self, *, session: BrowserSession) -> list[WebPageRef]: ...

    async def close_session(self, *, session: BrowserSession) -> None: ...

    async def shutdown(self) -> None: ...


@runtime_checkable
class SearchProvider(Protocol):
    name: str

    async def search(
        self,
        query: WebSearchQuery,
        *,
        backend: BrowserBackend,
        session: BrowserSession,
    ) -> list[WebSearchResult]: ...
