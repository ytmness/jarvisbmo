from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any


class ObsidianCliAdapter:
    """Optional Obsidian CLI wrappers — never arbitrary args from Cursor."""

    def __init__(self, binary: str | None = None) -> None:
        self.binary = binary or shutil.which("obsidian")

    @property
    def available(self) -> bool:
        return bool(self.binary)

    def version(self) -> str | None:
        if not self.binary:
            return None
        try:
            out = subprocess.run(
                [self.binary, "--version"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            return (out.stdout or out.stderr or "").strip() or None
        except Exception:
            return None


def detect_obsidian_status(vault_path: Path | None) -> dict[str, Any]:
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Obsidian" / "Obsidian.exe",
        Path(os.environ.get("PROGRAMFILES", "")) / "Obsidian" / "Obsidian.exe",
        Path(os.environ.get("ProgramFiles(x86)", "")) / "Obsidian" / "Obsidian.exe",
    ]
    installed_path = next((p for p in candidates if p.exists()), None)
    cli = ObsidianCliAdapter()
    uri_registered = False
    try:
        import winreg

        winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\obsidian")
        uri_registered = True
    except Exception:
        uri_registered = False
    return {
        "installed": installed_path is not None,
        "install_path": str(installed_path) if installed_path else None,
        "version": None,
        "cli_available": cli.available,
        "cli_version": cli.version() if cli.available else None,
        "uri_registered": uri_registered,
        "vault_configured": vault_path is not None,
        "vault_accessible": bool(vault_path and vault_path.exists()),
    }
