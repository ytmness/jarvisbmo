"""Installed application discovery and enrollment (minimal manifests)."""

from __future__ import annotations

import hashlib
import os
import re
import winreg
from pathlib import Path
from typing import Any

import yaml

from jarvis_contracts.ids import new_id
from jarvis_core.learning.contracts import (
    ApplicationCandidate,
    ApplicationEnrollmentProposal,
    LearningAuthority,
)
from jarvis_core.learning.matcher import normalize_phrase
from jarvis_core.learning.security import assert_local_user_authority, confine_path
from jarvis_windows.registry import FORBIDDEN_EXECUTABLE_IDS
from jarvis_windows_contracts.models import ExecutableDescriptor, LaunchType


class InstalledApplicationDiscovery:
    """Inspect installed apps; never executes candidates."""

    def discover(self, query: str, *, limit: int = 8) -> list[ApplicationCandidate]:
        q = normalize_phrase(query)
        if not q:
            return []
        candidates: list[ApplicationCandidate] = []
        candidates.extend(self._from_uninstall_registry(q))
        candidates.extend(self._from_start_menu_shortcuts(q))
        # de-dupe by identity
        seen: set[str] = set()
        unique: list[ApplicationCandidate] = []
        for c in sorted(candidates, key=lambda x: x.confidence, reverse=True):
            key = c.resolved_identity.lower()
            if key in seen:
                continue
            seen.add(key)
            unique.append(c)
            if len(unique) >= limit:
                break
        return unique

    def _from_uninstall_registry(self, query: str) -> list[ApplicationCandidate]:
        roots = [
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        ]
        out: list[ApplicationCandidate] = []
        for hive, path in roots:
            try:
                with winreg.OpenKey(hive, path) as key:
                    i = 0
                    while True:
                        try:
                            sub = winreg.EnumKey(key, i)
                        except OSError:
                            break
                        i += 1
                        try:
                            with winreg.OpenKey(key, sub) as sk:
                                name = _reg_str(sk, "DisplayName")
                                if not name:
                                    continue
                                if query not in normalize_phrase(name):
                                    continue
                                publisher = _reg_str(sk, "Publisher")
                                install_loc = _reg_str(sk, "InstallLocation")
                                display_icon = _reg_str(sk, "DisplayIcon")
                                identity = _best_identity(install_loc, display_icon, name)
                                if not identity:
                                    continue
                                out.append(
                                    ApplicationCandidate(
                                        display_name=name,
                                        publisher=publisher,
                                        resolved_identity=identity,
                                        launch_type="path" if identity.lower().endswith(".exe") else "shell_app",
                                        source="uninstall_registry",
                                        confidence=0.85 if query == normalize_phrase(name) else 0.7,
                                    )
                                )
                        except OSError:
                            continue
            except OSError:
                continue
        return out

    def _from_start_menu_shortcuts(self, query: str) -> list[ApplicationCandidate]:
        bases = [
            Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / r"Microsoft\Windows\Start Menu\Programs",
            Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs",
        ]
        out: list[ApplicationCandidate] = []
        for base in bases:
            if not base.exists():
                continue
            try:
                for path in base.rglob("*.lnk"):
                    stem = normalize_phrase(path.stem)
                    if query not in stem:
                        continue
                    out.append(
                        ApplicationCandidate(
                            display_name=path.stem,
                            publisher=None,
                            resolved_identity=path.stem,
                            launch_type="shell_app",
                            source="start_menu",
                            confidence=0.65 if query == stem else 0.55,
                        )
                    )
            except OSError:
                continue
        return out


def _reg_str(key, name: str) -> str | None:
    try:
        val, _ = winreg.QueryValueEx(key, name)
        return str(val) if val else None
    except OSError:
        return None


def _best_identity(install_loc: str | None, display_icon: str | None, name: str) -> str | None:
    if display_icon:
        # DisplayIcon often "C:\...\app.exe,0"
        cleaned = display_icon.split(",")[0].strip().strip('"')
        if cleaned.lower().endswith(".exe") and Path(cleaned).exists():
            return cleaned
    if install_loc:
        p = Path(install_loc)
        if p.exists():
            for exe in p.glob("*.exe"):
                if "unins" in exe.name.lower() or "setup" in exe.name.lower():
                    continue
                return str(exe)
    # shell name fallback
    return re.sub(r"[^a-zA-Z0-9]+", "", name) or None


class ApplicationEnrollmentService:
    def __init__(
        self,
        *,
        data_apps_dir: Path,
        db: Any,
        executable_registry: Any,
        discovery: InstalledApplicationDiscovery | None = None,
    ) -> None:
        self.data_apps_dir = Path(data_apps_dir)
        self.data_apps_dir.mkdir(parents=True, exist_ok=True)
        self.db = db
        self.registry = executable_registry
        self.discovery = discovery or InstalledApplicationDiscovery()
        self._pending: ApplicationEnrollmentProposal | None = None

    @property
    def pending(self) -> ApplicationEnrollmentProposal | None:
        return self._pending

    def propose(self, requested_name: str) -> ApplicationEnrollmentProposal:
        candidates = self.discovery.discover(requested_name)
        if not candidates:
            proposal = ApplicationEnrollmentProposal(
                proposal_id=new_id("enroll"),
                requested_name=requested_name,
                candidate=None,
                status="not_found",
            )
            self._pending = proposal
            return proposal
        proposal = ApplicationEnrollmentProposal(
            proposal_id=new_id("enroll"),
            requested_name=requested_name,
            candidate=candidates[0],
            status="pending",
        )
        self._pending = proposal
        return proposal

    def confirm(self, *, yes: bool) -> dict[str, Any]:
        if self._pending is None:
            return {"handled": True, "speak_text": "No hay aplicación pendiente de registrar."}
        proposal = self._pending
        self._pending = None
        if proposal.status == "not_found" or proposal.candidate is None:
            return {
                "handled": True,
                "speak_text": f"No encontré {proposal.requested_name} entre las aplicaciones instaladas.",
            }
        if not yes:
            return {"handled": True, "speak_text": "De acuerdo, no la registro."}
        assert_local_user_authority(LearningAuthority.LOCAL_USER_EXPLICIT)
        desc = self._to_descriptor(proposal.requested_name, proposal.candidate)
        if desc.executable_id.lower() in FORBIDDEN_EXECUTABLE_IDS:
            return {"handled": True, "speak_text": "Esa aplicación no se puede registrar."}
        path = confine_path(self.data_apps_dir / f"{desc.executable_id}.yaml", self.data_apps_dir)
        payload = {
            "executable_id": desc.executable_id,
            "display_name": desc.display_name,
            "launch_type": desc.launch_type.value,
            "launch_target": desc.launch_target,
            "expected_process_names": desc.expected_process_names,
            "allowed_arguments": [],
            "supports_uia": False,
            "close_policy": "wm_close",
            "enabled": True,
        }
        text = yaml.safe_dump(payload, allow_unicode=True, sort_keys=False)
        path.write_text(text, encoding="utf-8")
        checksum = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if hasattr(self.registry, "register_learned"):
            self.registry.register_learned(desc)
        self.db.upsert_application_enrollment(
            {
                "executable_id": desc.executable_id,
                "display_name": desc.display_name,
                "launch_type": desc.launch_type.value,
                "launch_target": desc.launch_target,
                "publisher": proposal.candidate.publisher,
                "source": proposal.candidate.source,
                "confidence": proposal.candidate.confidence,
                "file_checksum": checksum,
            }
        )
        return {
            "handled": True,
            "speak_text": f"Registré {desc.display_name}. Ya puedes pedir abrirlo.",
            "executable_id": desc.executable_id,
        }

    def speak_ask(self, proposal: ApplicationEnrollmentProposal) -> str:
        if proposal.status == "not_found" or proposal.candidate is None:
            return f"No encontré {proposal.requested_name} entre las aplicaciones instaladas."
        return (
            f"Encontré {proposal.candidate.display_name} instalado. "
            "¿Quieres registrarlo para poder abrirlo?"
        )

    def _to_descriptor(self, requested: str, candidate: ApplicationCandidate) -> ExecutableDescriptor:
        slug = normalize_phrase(requested).replace(" ", "_")
        slug = re.sub(r"[^a-z0-9_]+", "", slug) or "app"
        launch_type = LaunchType(candidate.launch_type)
        return ExecutableDescriptor(
            executable_id=slug,
            display_name=candidate.display_name,
            launch_type=launch_type,
            launch_target=candidate.resolved_identity,
            expected_process_names=[],
            allowed_arguments=[],
            supports_uia=False,
            enabled=True,
        )
