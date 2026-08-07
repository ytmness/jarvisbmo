from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from jarvis_contracts.enums import RiskLevel
from jarvis_windows.manifests import ManifestStore
from jarvis_windows_contracts.models import UISelector


@dataclass
class RiskResolution:
    base_tool_risk: RiskLevel
    manifest_risk: RiskLevel | None
    effective_risk: RiskLevel | None
    manifest_id: str | None
    manifest_version: int | None
    denial_rule_id: str | None = None


class RiskResolver(Protocol):
    def resolve(self, tool_id: str, arguments: dict[str, Any], base_risk: RiskLevel) -> RiskResolution: ...


MUTANT_TOOLS = {
    "ui.invoke": "invoke",
    "ui.set_value": "set_value",
    "ui.select": "select",
    "ui.toggle": "toggle",
}


@dataclass
class WindowsRiskResolver:
    manifests: ManifestStore
    window_exe_lookup: Any  # callable window_id -> executable_id | None

    def resolve(self, tool_id: str, arguments: dict[str, Any], base_risk: RiskLevel) -> RiskResolution:
        if tool_id in {"ui.inspect", "ui.find"}:
            action = "inspect" if tool_id == "ui.inspect" else "find"
            exe = self._exe(arguments)
            if not exe:
                return RiskResolution(base_risk, None, RiskLevel.L0, None, None, None)
            risk, denial, manifest = self.manifests.resolve_action(exe, action, None, None)
            if denial:
                return RiskResolution(base_risk, None, None, None, None, denial)
            return RiskResolution(
                base_risk,
                risk,
                risk or RiskLevel.L0,
                manifest.executable_id if manifest else None,
                manifest.manifest_version if manifest else None,
            )

        if tool_id in MUTANT_TOOLS:
            action = MUTANT_TOOLS[tool_id]
            exe = self._exe(arguments)
            if not exe:
                return RiskResolution(base_risk, None, None, None, None, "manifest_missing")
            selector = None
            if isinstance(arguments.get("selector"), dict):
                selector = UISelector(**arguments["selector"])
            risk, denial, manifest = self.manifests.resolve_action(
                exe, action, arguments.get("control_id"), selector
            )
            if denial:
                return RiskResolution(
                    base_risk,
                    None,
                    None,
                    manifest.executable_id if manifest else None,
                    manifest.manifest_version if manifest else None,
                    denial,
                )
            return RiskResolution(
                base_risk,
                risk,
                risk,
                manifest.executable_id if manifest else None,
                manifest.manifest_version if manifest else None,
            )

        return RiskResolution(base_risk, None, base_risk, None, None, None)

    def _exe(self, arguments: dict[str, Any]) -> str | None:
        if arguments.get("executable_id"):
            return str(arguments["executable_id"])
        window_id = arguments.get("window_id")
        if window_id and self.window_exe_lookup:
            return self.window_exe_lookup(window_id)
        return None
