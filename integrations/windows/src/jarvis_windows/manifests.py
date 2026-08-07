from __future__ import annotations

from pathlib import Path

import yaml

from jarvis_contracts.enums import RiskLevel
from jarvis_windows_contracts.errors import WindowsErrorCode
from jarvis_windows_contracts.models import (
    ApplicationAutomationManifest,
    ManifestAction,
    ManifestControl,
    UISelector,
)

MUTANT_ACTIONS = frozenset({"invoke", "set_value", "select", "toggle"})


class ManifestValidationError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class ManifestStore:
    def __init__(self, manifests: dict[str, ApplicationAutomationManifest] | None = None) -> None:
        self._by_id = manifests or {}

    @classmethod
    def load(cls, root: Path) -> ManifestStore:
        mdir = root / "config" / "windows" / "manifests"
        out: dict[str, ApplicationAutomationManifest] = {}
        if mdir.exists():
            for path in sorted(mdir.glob("*.yaml")):
                raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
                manifest = _parse_manifest(raw)
                _validate_floor(manifest)
                out[manifest.executable_id] = manifest
        return cls(out)

    def get(self, executable_id: str) -> ApplicationAutomationManifest | None:
        m = self._by_id.get(executable_id)
        if m is None or not m.enabled:
            return None
        return m

    def resolve_action(
        self,
        executable_id: str,
        action: str,
        control_id: str | None,
        selector: UISelector | None,
    ) -> tuple[RiskLevel | None, str | None, ApplicationAutomationManifest | None]:
        """Return (effective_risk, denial_rule_id, manifest)."""
        m = self.get(executable_id)
        if m is None:
            return None, "manifest_missing", None
        if action in {"inspect", "find"}:
            ok = m.allow_inspect if action == "inspect" else m.allow_find
            if not ok:
                return None, "manifest_action_not_allowed", m
            return RiskLevel.L0, None, m
        if action not in MUTANT_ACTIONS:
            return None, "manifest_action_not_allowed", m

        control = None
        if control_id and control_id in m.controls:
            control = m.controls[control_id]
        elif selector is not None:
            for c in m.controls.values():
                if _selector_matches(c.selector, selector):
                    control = c
                    break
        if control is None:
            return None, "manifest_action_not_allowed", m
        act = control.actions.get(action)
        if act is None or not act.allowed:
            return None, "manifest_action_not_allowed", m
        risk = act.risk
        if risk == RiskLevel.L0:
            return None, "manifest_risk_floor_violation", m
        return risk, None, m


def _parse_manifest(raw: dict) -> ApplicationAutomationManifest:
    controls: dict[str, ManifestControl] = {}
    for cid, craw in (raw.get("controls") or {}).items():
        sel = craw.get("selector") or {}
        selector = UISelector(
            automation_id=sel.get("automation_id"),
            control_type=sel.get("control_type"),
            name=sel.get("name"),
            class_name=sel.get("class_name"),
            ancestors=list(sel.get("ancestors") or []),
            index=sel.get("index"),
            allow_index=bool(sel.get("allow_index", False)),
        )
        actions: dict[str, ManifestAction] = {}
        for aname, araw in (craw.get("actions") or {}).items():
            actions[aname] = ManifestAction(
                allowed=bool(araw.get("allowed", False)),
                risk=RiskLevel(araw.get("risk", "L2")),
                postconditions=list(araw.get("postconditions") or []),
            )
        controls[cid] = ManifestControl(selector=selector, actions=actions)
    return ApplicationAutomationManifest(
        executable_id=raw["executable_id"],
        manifest_version=int(raw.get("manifest_version", 1)),
        enabled=bool(raw.get("enabled", True)),
        allow_inspect=bool(raw.get("allow_inspect", True)),
        allow_find=bool(raw.get("allow_find", True)),
        controls=controls,
        forbidden_elements=list(raw.get("forbidden_elements") or []),
        sensitive_regions=list(raw.get("sensitive_regions") or []),
    )


def _validate_floor(manifest: ApplicationAutomationManifest) -> None:
    for cid, control in manifest.controls.items():
        for aname, action in control.actions.items():
            if aname in MUTANT_ACTIONS and action.allowed and action.risk == RiskLevel.L0:
                raise ManifestValidationError(
                    WindowsErrorCode.MANIFEST_INVALID.value,
                    f"Mutant action {aname} on {cid} cannot be L0",
                )


def _selector_matches(declared: UISelector, requested: UISelector) -> bool:
    if declared.automation_id and requested.automation_id and declared.automation_id != requested.automation_id:
        return False
    if declared.control_type and requested.control_type and declared.control_type != requested.control_type:
        return False
    if declared.name and requested.name and declared.name != requested.name:
        return False
    if declared.automation_id and requested.automation_id == declared.automation_id:
        return True
    return declared.model_dump() == requested.model_dump()
