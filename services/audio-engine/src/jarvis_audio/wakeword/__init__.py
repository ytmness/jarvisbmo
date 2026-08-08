"""Wake-word backend ports and licensing gate."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, Protocol


class WakeBackendKind(StrEnum):
    PUSH_TO_TALK = "push_to_talk"
    FAKE = "fake"
    LOCAL = "local"


PROHIBITED_MODEL_IDS = frozenset(
    {
        "hey_jarvis",
        "hey-jarvis",
        "alexa",
        "hey_mycroft",
        "hey-mycroft",
        "hey_rhasspy",
    }
)


@dataclass
class WakeWordModelManifest:
    model_id: str
    phrase: str
    framework: str
    framework_license: str
    backbone: str | None = None
    backbone_license: str | None = None
    positive_data_sources: list[str] = field(default_factory=list)
    negative_data_sources: list[str] = field(default_factory=list)
    synthetic_voice_sources: list[str] = field(default_factory=list)
    dataset_licenses: list[str] = field(default_factory=list)
    training_date: str | None = None
    model_hash: str | None = None
    commercial_use_verified: bool = False
    provenance: str = ""

    def validate_for_production(self) -> None:
        mid = (self.model_id or "").strip().lower().replace(" ", "_")
        if mid in PROHIBITED_MODEL_IDS or "hey_jarvis" in mid:
            raise ValueError("WAKE_MODEL_PROHIBITED: pretrained hey_jarvis / NC community models forbidden")
        if not self.commercial_use_verified:
            raise ValueError("WAKE_MODEL_NOT_COMMERCIAL: commercial_use_verified must be true")
        licenses = " ".join(
            [
                self.framework_license or "",
                self.backbone_license or "",
                *self.dataset_licenses,
            ]
        ).lower()
        for banned in ("noncommercial", "non-commercial", "cc-by-nc", "unknown"):
            if banned in licenses:
                raise ValueError(f"WAKE_MODEL_LICENSE_BANNED: {banned}")


class WakeWordBackend(Protocol):
    kind: WakeBackendKind

    async def start(self) -> None: ...

    async def stop(self) -> None: ...

    async def wait_for_wake(self, *, timeout_ms: int | None = None) -> dict[str, Any]:
        """Return {detected: bool, phrase?: str, backend: str}."""
        ...


@dataclass
class PushToTalkWakeBackend:
    """Temporary default: wake is an explicit API / user action, not always-on STT."""

    kind: WakeBackendKind = WakeBackendKind.PUSH_TO_TALK
    _armed: bool = False

    async def start(self) -> None:
        self._armed = True

    async def stop(self) -> None:
        self._armed = False

    async def wait_for_wake(self, *, timeout_ms: int | None = None) -> dict[str, Any]:
        # Caller arms PTT by invoking the conversation loop / capture endpoint.
        return {
            "detected": self._armed,
            "phrase": "push_to_talk",
            "backend": self.kind.value,
            "at": datetime.now(timezone.utc).isoformat(),
        }

    def arm(self) -> None:
        self._armed = True


@dataclass
class FakeWakeWordBackend:
    kind: WakeBackendKind = WakeBackendKind.FAKE
    detect_next: bool = True
    phrase: str = "Jarvis"

    async def start(self) -> None:
        return None

    async def stop(self) -> None:
        return None

    async def wait_for_wake(self, *, timeout_ms: int | None = None) -> dict[str, Any]:
        return {
            "detected": self.detect_next,
            "phrase": self.phrase if self.detect_next else None,
            "backend": self.kind.value,
        }


@dataclass
class LocalWakeWordBackend:
    """Loads only commercially verified manifests. No continuous Whisper."""

    manifest: WakeWordModelManifest
    kind: WakeBackendKind = WakeBackendKind.LOCAL
    _ready: bool = False

    def __post_init__(self) -> None:
        self.manifest.validate_for_production()

    async def start(self) -> None:
        self._ready = True

    async def stop(self) -> None:
        self._ready = False

    async def wait_for_wake(self, *, timeout_ms: int | None = None) -> dict[str, Any]:
        return {
            "detected": False,
            "phrase": None,
            "backend": self.kind.value,
            "model_id": self.manifest.model_id,
            "error_code": "WAKE_MODEL_RUNTIME_NOT_WIRED",
            "ready": self._ready,
        }


# Spec alias — same gate as LocalWakeWordBackend.
CommercialLocalWakeWordBackend = LocalWakeWordBackend


def build_wake_backend(mode: str | None = None) -> WakeWordBackend:
    m = (mode or "push_to_talk").lower()
    if m == "fake":
        return FakeWakeWordBackend()
    if m in {"local", "commercial_local"}:
        raise ValueError("WAKE_MODEL_MISSING: set a verified WakeWordModelManifest before using local mode")
    return PushToTalkWakeBackend()
