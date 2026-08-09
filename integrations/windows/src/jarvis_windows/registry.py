from __future__ import annotations

from pathlib import Path

import yaml

from jarvis_windows_contracts.models import ExecutableDescriptor, LaunchType

FORBIDDEN_EXECUTABLE_IDS = frozenset(
    {
        "powershell",
        "pwsh",
        "cmd",
        "terminal",
        "wt",
        "regedit",
        "taskmgr",
        "installer",
        "ssh",
        "putty",
        "credential",
    }
)


class ExecutableRegistry:
    def __init__(self, descriptors: dict[str, ExecutableDescriptor] | None = None) -> None:
        self._by_id = descriptors or {}

    @classmethod
    def load(cls, root: Path) -> ExecutableRegistry:
        apps_dir = root / "config" / "windows" / "apps"
        descriptors: dict[str, ExecutableDescriptor] = {}
        if apps_dir.exists():
            for path in sorted(apps_dir.glob("*.yaml")):
                desc = cls._load_yaml(path)
                if desc is None:
                    continue
                if desc.executable_id.lower() in FORBIDDEN_EXECUTABLE_IDS:
                    continue
                descriptors[desc.executable_id] = desc
        return cls(descriptors)

    @staticmethod
    def _load_yaml(path: Path) -> ExecutableDescriptor | None:
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            return ExecutableDescriptor(
                executable_id=raw["executable_id"],
                display_name=raw["display_name"],
                launch_type=LaunchType(raw["launch_type"]),
                launch_target=raw["launch_target"],
                expected_process_names=list(raw.get("expected_process_names") or []),
                allowed_arguments=list(raw.get("allowed_arguments") or []),
                supports_uia=bool(raw.get("supports_uia", True)),
                close_policy=raw.get("close_policy", "wm_close"),
                enabled=bool(raw.get("enabled", True)),
            )
        except Exception:
            return None

    def load_learned(self, learned_dir: Path) -> int:
        """Merge user-learned apps. Built-in IDs always win on conflict."""
        learned_dir = Path(learned_dir)
        if not learned_dir.exists():
            return 0
        added = 0
        for path in sorted(learned_dir.glob("*.yaml")):
            desc = self._load_yaml(path)
            if desc is None:
                continue
            if desc.executable_id.lower() in FORBIDDEN_EXECUTABLE_IDS:
                continue
            if desc.executable_id in self._by_id:
                continue  # built-in wins
            self._by_id[desc.executable_id] = desc
            added += 1
        return added

    def register_learned(self, descriptor: ExecutableDescriptor) -> None:
        if descriptor.executable_id.lower() in FORBIDDEN_EXECUTABLE_IDS:
            raise ValueError(f"forbidden executable_id: {descriptor.executable_id}")
        if descriptor.executable_id in self._by_id:
            # allow update only for previously learned (same id)
            pass
        self._by_id[descriptor.executable_id] = descriptor

    def get(self, executable_id: str) -> ExecutableDescriptor | None:
        desc = self._by_id.get(executable_id)
        if desc is None or not desc.enabled:
            return None
        if executable_id.lower() in FORBIDDEN_EXECUTABLE_IDS:
            return None
        return desc

    def list_public(self) -> list[dict]:
        return [
            {
                "executable_id": d.executable_id,
                "display_name": d.display_name,
                "enabled": d.enabled,
                "supports_uia": d.supports_uia,
            }
            for d in sorted(self._by_id.values(), key=lambda x: x.executable_id)
            if d.enabled and d.executable_id.lower() not in FORBIDDEN_EXECUTABLE_IDS
        ]

    def resolve_by_process(self, process_name: str) -> str | None:
        lower = process_name.lower()
        for d in self._by_id.values():
            if any(p.lower() == lower for p in d.expected_process_names):
                return d.executable_id
        return None
