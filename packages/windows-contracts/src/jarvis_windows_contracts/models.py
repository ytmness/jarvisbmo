from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from jarvis_contracts.enums import RiskLevel
from jarvis_contracts.ids import new_id


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class VerificationStatus(StrEnum):
    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    FAILED = "failed"
    SKIPPED = "skipped"


class LaunchType(StrEnum):
    PATH = "path"
    APP_URI = "app_uri"
    SHELL_APP = "shell_app"


class WindowRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    window_id: str = Field(default_factory=lambda: new_id("win"))
    hwnd: int
    pid: int
    process_name: str
    executable_id: str | None = None
    title_sanitized: str = ""
    title_hash: str = ""
    class_name: str = ""
    visible: bool = True
    minimized: bool = False
    foreground: bool = False
    integrity_level: str | None = None
    resolved_at: datetime = Field(default_factory=utc_now)


class UISelector(BaseModel):
    model_config = ConfigDict(extra="forbid")

    automation_id: str | None = None
    control_type: str | None = None
    name: str | None = None
    class_name: str | None = None
    ancestors: list[dict[str, str]] = Field(default_factory=list)
    index: int | None = None
    allow_index: bool = False


class UIElementRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    element_id: str = Field(default_factory=lambda: new_id("uie"))
    window_ref: str
    automation_id: str | None = None
    control_type: str | None = None
    name: str | None = None
    class_name: str | None = None
    framework_id: str | None = None
    is_enabled: bool = True
    is_offscreen: bool = False
    supported_patterns: list[str] = Field(default_factory=list)
    selector: UISelector | None = None
    runtime_identity: str | None = None
    sensitive: bool = False
    resolved_at: datetime = Field(default_factory=utc_now)


class VolumeState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: int = Field(ge=0, le=100)
    muted: bool = False


class ExecutableDescriptor(BaseModel):
    model_config = ConfigDict(extra="forbid")

    executable_id: str
    display_name: str
    launch_type: LaunchType
    launch_target: str
    expected_process_names: list[str] = Field(default_factory=list)
    allowed_arguments: list[str] = Field(default_factory=list)
    supports_uia: bool = True
    close_policy: Literal["wm_close"] = "wm_close"
    enabled: bool = True


class ManifestAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allowed: bool = False
    risk: RiskLevel = RiskLevel.L2
    postconditions: list[str] = Field(default_factory=list)


class ManifestControl(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selector: UISelector
    actions: dict[str, ManifestAction] = Field(default_factory=dict)


class ApplicationAutomationManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    executable_id: str
    manifest_version: int = 1
    enabled: bool = True
    allow_inspect: bool = True
    allow_find: bool = True
    controls: dict[str, ManifestControl] = Field(default_factory=dict)
    forbidden_elements: list[str] = Field(default_factory=list)
    sensitive_regions: list[str] = Field(default_factory=list)


class ActionReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action_id: str
    tool_id: str
    target_type: str
    target_identity: str
    requested_at: datetime
    authorized_at: datetime | None = None
    executed_at: datetime | None = None
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED
    duration_ms: int = 0
    policy_decision_id: str | None = None
    confirmation_id: str | None = None
    result_code: str = "ok"
    reversible: bool = False
    undo_action_id: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)
