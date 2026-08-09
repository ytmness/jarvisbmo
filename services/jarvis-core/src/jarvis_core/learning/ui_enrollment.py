"""UI automation enrollment — extends manifests only with explicit user confirmation."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field

from jarvis_contracts.enums import RiskLevel
from jarvis_contracts.ids import new_id
from jarvis_core.learning.security import assert_local_user_authority, confine_path
from jarvis_core.learning.contracts import LearningAuthority
from jarvis_windows_contracts.errors import WindowsErrorCode
from jarvis_windows_contracts.models import (
    ManifestAction,
    ManifestControl,
    SelectorStabilityScore,
    UISelector,
)


def score_selector(selector: dict[str, Any] | UISelector) -> SelectorStabilityScore:
    if isinstance(selector, UISelector):
        data = selector.model_dump(mode="python")
    else:
        data = dict(selector or {})
    reasons: list[str] = []
    score = 0.0
    if data.get("automation_id"):
        score += 0.55
        reasons.append("has_automation_id")
    if data.get("control_type"):
        score += 0.25
        reasons.append("has_control_type")
    if data.get("name") and not data.get("automation_id"):
        score += 0.15
        reasons.append("name_only_fragile")
    if data.get("ancestors"):
        score += 0.05
        reasons.append("has_ancestry")
    if data.get("index") is not None:
        score -= 0.3
        reasons.append("index_unstable")
    score = max(0.0, min(1.0, score))
    stable = score >= 0.7 and bool(data.get("automation_id") and data.get("control_type"))
    return SelectorStabilityScore(score=score, reasons=reasons, stable=stable)


class ApplicationAutomationEnrollmentProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proposal_id: str = Field(default_factory=lambda: new_id("uiaen"))
    executable_id: str
    control_semantic_id: str
    action: str = "invoke"
    selector: dict[str, Any]
    stability: SelectorStabilityScore
    risk: RiskLevel = RiskLevel.L1
    postconditions: list[str] = Field(default_factory=list)
    status: str = "proposed"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class UIAutomationEnrollmentService:
    """Propose and confirm per-control UIA enrollment into app manifests."""

    def __init__(self, *, manifests_dir: Path, learned_apps_dir: Path | None = None) -> None:
        self.manifests_dir = Path(manifests_dir)
        self.learned_apps_dir = Path(learned_apps_dir) if learned_apps_dir else None
        self._pending: dict[str, ApplicationAutomationEnrollmentProposal] = {}

    def propose(
        self,
        *,
        executable_id: str,
        control_semantic_id: str,
        selector: dict[str, Any],
        action: str = "invoke",
        risk: RiskLevel = RiskLevel.L1,
        postconditions: list[str] | None = None,
    ) -> ApplicationAutomationEnrollmentProposal:
        stability = score_selector(selector)
        proposal = ApplicationAutomationEnrollmentProposal(
            executable_id=executable_id,
            control_semantic_id=control_semantic_id,
            action=action,
            selector=dict(selector),
            stability=stability,
            risk=risk,
            postconditions=list(postconditions or []),
            status="proposed" if stability.stable else "needs_extra_confirmation",
        )
        if not stability.stable and not selector.get("automation_id"):
            # Reject extremely fragile selectors without AutomationId.
            proposal = proposal.model_copy(
                update={
                    "status": "rejected",
                }
            )
            # Still store so caller can inspect
        self._pending[proposal.proposal_id] = proposal
        return proposal

    def confirm(self, proposal_id: str, *, authority: LearningAuthority = LearningAuthority.LOCAL_USER_EXPLICIT) -> dict[str, Any]:
        assert_local_user_authority(authority)
        proposal = self._pending.get(proposal_id)
        if proposal is None:
            return {"error_code": "proposal_not_found"}
        if proposal.status == "rejected":
            return {
                "error_code": WindowsErrorCode.SELECTOR_UNSTABLE.value,
                "stability": proposal.stability.model_dump(mode="json"),
            }
        if proposal.status == "needs_extra_confirmation":
            # First confirm acknowledges unstable selector; flip to ready for second confirm.
            proposal = proposal.model_copy(update={"status": "awaiting_final_confirm"})
            self._pending[proposal_id] = proposal
            return {
                "status": "awaiting_final_confirm",
                "error_code": WindowsErrorCode.SELECTOR_UNSTABLE.value,
                "message": "Selector is fragile; confirm again to enroll.",
                "proposal": proposal.model_dump(mode="json"),
            }
        # proposed or awaiting_final_confirm → write manifest extension
        path = self._manifest_path(proposal.executable_id)
        data = self._load_yaml(path)
        controls = data.setdefault("controls", {})
        controls[proposal.control_semantic_id] = {
            "selector": proposal.selector,
            "actions": {
                proposal.action: {
                    "allowed": True,
                    "risk": proposal.risk.value,
                    "postconditions": proposal.postconditions,
                }
            },
        }
        data["executable_id"] = proposal.executable_id
        data.setdefault("manifest_version", 1)
        data.setdefault("enabled", True)
        data.setdefault("allow_inspect", True)
        data.setdefault("allow_find", True)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
        proposal = proposal.model_copy(update={"status": "enrolled"})
        self._pending[proposal_id] = proposal
        return {
            "status": "enrolled",
            "manifest_path": str(path),
            "proposal": proposal.model_dump(mode="json"),
        }

    def get(self, proposal_id: str) -> ApplicationAutomationEnrollmentProposal | None:
        return self._pending.get(proposal_id)

    def _manifest_path(self, executable_id: str) -> Path:
        # Prefer extending learned apps dir when present; never auto-edit built-ins
        # without an explicit learned overlay.
        if self.learned_apps_dir is not None:
            candidate = self.learned_apps_dir / f"{executable_id}.uia.yaml"
            return confine_path(candidate, self.learned_apps_dir)
        return self.manifests_dir / f"{executable_id}.yaml"

    @staticmethod
    def _load_yaml(path: Path) -> dict[str, Any]:
        if not path.is_file():
            return {}
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict):
            return {}
        return raw
