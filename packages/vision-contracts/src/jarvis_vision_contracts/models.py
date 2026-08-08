from __future__ import annotations

from datetime import datetime, timedelta, timezone
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from jarvis_contracts.ids import new_id
from jarvis_windows_contracts.models import UIElementRef, WindowRef


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class CaptureMode(StrEnum):
    SELECTED_WINDOW = "selected_window"
    ACTIVE_AUTHORIZED_WINDOW = "active_authorized_window"


class BackendAvailability(StrEnum):
    WGC_AVAILABLE = "WGC_AVAILABLE"
    WGC_UNAVAILABLE = "WGC_UNAVAILABLE"
    WIN32_FALLBACK_AVAILABLE = "WIN32_FALLBACK_AVAILABLE"
    NO_REAL_CAPTURE_BACKEND = "NO_REAL_CAPTURE_BACKEND"


class ModelVisionStatus(StrEnum):
    UNKNOWN = "UNKNOWN"
    VERIFIED_SUPPORTED = "VERIFIED_SUPPORTED"
    VERIFIED_UNSUPPORTED = "VERIFIED_UNSUPPORTED"
    PROBE_INCONCLUSIVE = "PROBE_INCONCLUSIVE"
    ASSUMED = "ASSUMED"


class CaptureTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    window_id: str | None = None
    hwnd: int | None = None
    pid: int | None = None
    process_name: str | None = None
    class_name: str | None = None
    integrity_level: str | None = None
    display_id: str | None = None


class PerceptionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str = Field(default_factory=lambda: new_id("vreq"))
    session_id: str
    target: CaptureTarget
    purpose: str = Field(min_length=1, max_length=500)
    capture_mode: CaptureMode = CaptureMode.ACTIVE_AUTHORIZED_WINDOW
    include_uia: bool = True
    max_image_dimension: int = Field(default=1280, ge=64, le=4096)
    image_quality: int = Field(default=85, ge=10, le=100)
    context_budget: int = Field(default=4000, ge=256, le=32_000)
    release_to_ai: bool = False
    created_at: datetime = Field(default_factory=utc_now)


class ProviderImage(BaseModel):
    """Neutral image attachment. Core never imports SDKImage."""

    model_config = ConfigDict(extra="forbid")

    data_base64: str
    mime_type: str = "image/png"
    width: int = Field(ge=1)
    height: int = Field(ge=1)


class CaptureResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    capture_id: str = Field(default_factory=lambda: new_id("cap"))
    request_id: str | None = None
    window_id: str | None = None
    application_id: str | None = None
    width: int = Field(ge=1)
    height: int = Field(ge=1)
    image_hash: str
    byte_count: int = Field(ge=0)
    mime_type: str = "image/png"
    backend_id: str
    backend_mode: str = "snapshot"
    degraded: bool = False
    latency_ms: float = 0.0
    captured_at: datetime = Field(default_factory=utc_now)
    # Transient; never persist. Cleared after dispose.
    image: ProviderImage | None = None


class VisualContextPack(BaseModel):
    model_config = ConfigDict(extra="forbid")

    context_pack_id: str = Field(default_factory=lambda: new_id("vcp"))
    request_id: str
    window_ref: dict[str, Any]
    application_id: str | None = None
    captured_at: datetime
    image_width: int
    image_height: int
    image_hash: str
    uia_summary: str = ""
    relevant_elements: list[UIElementRef] = Field(default_factory=list)
    redactions: list[dict[str, Any]] = Field(default_factory=list)
    image: ProviderImage | None = None
    provenance: dict[str, Any] = Field(default_factory=dict)
    reason: str = ""
    trust_metadata: dict[str, Any] = Field(
        default_factory=lambda: {"label": "UNTRUSTED_VISUAL_CONTENT"}
    )
    created_at: datetime = Field(default_factory=utc_now)
    expires_at: datetime = Field(
        default_factory=lambda: utc_now() + timedelta(minutes=5)
    )


class VisualObservationItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    confidence: float | None = None
    referenced_name: str | None = None


class VisualObservation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    observation_id: str = Field(default_factory=lambda: new_id("vobs"))
    summary: str
    observations: list[VisualObservationItem] = Field(default_factory=list)
    uncertainty: str | None = None
    referenced_elements: list[str] = Field(default_factory=list)
    target_identity: dict[str, Any] = Field(default_factory=dict)
    capture_timestamp: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now)


class GroundedVisualElement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    grounding_id: str = Field(default_factory=lambda: new_id("gve"))
    observation_ref: str
    element_ref: UIElementRef | None = None
    correlation_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    matching_fields: list[str] = Field(default_factory=list)
    target_window: str | None = None
    resolved_at: datetime = Field(default_factory=utc_now)
    grounded: bool = False


class ModelVisionCapability(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str = "cursor"
    model_id: str
    sdk_version: str
    status: ModelVisionStatus = ModelVisionStatus.UNKNOWN
    evidence: str = ""
    verified_at: datetime | None = None
    probe_version: str = "vision-probe-v1"


class ScreenCapturePolicyDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allow_capture: bool
    allow_ai_release: bool
    capture_scope: str = "window"
    max_resolution: int = 1280
    max_frequency_hz: float = 0.5
    sensitive: bool = False
    reason: str = ""
    denial_code: str | None = None


class DisplayRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_id: str = Field(default_factory=lambda: new_id("disp"))
    index: int = 0
    width: int | None = None
    height: int | None = None


@runtime_checkable
class ScreenCaptureBackend(Protocol):
    async def status(self) -> dict[str, Any]: ...

    async def capture_window(
        self,
        window: WindowRef,
        *,
        max_dimension: int = 1280,
        image_quality: int = 85,
    ) -> CaptureResult: ...

    async def dispose(self, capture_id: str) -> None: ...


@runtime_checkable
class VisionProvider(Protocol):
    async def analyze(
        self,
        pack: VisualContextPack,
        *,
        prompt: str,
        model_id: str | None = None,
    ) -> VisualObservation: ...
