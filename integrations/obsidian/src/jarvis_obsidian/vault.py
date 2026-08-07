from __future__ import annotations

import os
import re
import stat
from pathlib import Path

from jarvis_memory_contracts.errors import MemoryErrorCode

ALLOWED_TOP = frozenset(
    {"Inbox", "Projects", "Decisions", "Procedures", "Ideas", "Summaries", "Daily", "Archive", "Jarvis"}
)
DEVICE_NAMES = frozenset({"CON", "PRN", "AUX", "NUL", "COM1", "LPT1"})
JARVIS_MARKER = ".jarvis-vault"


class VaultError(Exception):
    def __init__(self, code: MemoryErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class VaultLocator:
    def __init__(self, vault_root: Path | None) -> None:
        self._root = vault_root.resolve() if vault_root is not None else None

    @classmethod
    def from_env(cls) -> VaultLocator:
        override = os.environ.get("JARVIS_MEMORY_VAULT_PATH", "").strip()
        if override:
            return cls(Path(os.path.expandvars(override)).expanduser())
        home = Path(os.path.expandvars("%USERPROFILE%")).expanduser()
        return cls(home / "Documents" / "Jarvis Vault")

    @property
    def root(self) -> Path | None:
        return self._root

    def configured(self) -> bool:
        return self._root is not None

    def exists(self) -> bool:
        return bool(self._root and self._root.exists() and self._root.is_dir())

    def is_initialized(self) -> bool:
        return bool(self.exists() and (self._root / JARVIS_MARKER).exists())

    def require(self) -> Path:
        if self._root is None:
            raise VaultError(MemoryErrorCode.MEMORY_VAULT_NOT_CONFIGURED, "vault path unset")
        if not self.exists():
            raise VaultError(MemoryErrorCode.MEMORY_VAULT_NOT_CONFIGURED, "vault missing")
        return self._root

    def resolve_relative(self, relative_path: str) -> Path:
        root = self.require()
        rel = (relative_path or "").replace("\\", "/").strip().lstrip("/")
        if not rel:
            raise VaultError(MemoryErrorCode.MEMORY_PATH_OUTSIDE_VAULT, "empty path")
        if rel.startswith("..") or "/../" in f"/{rel}/" or rel.endswith("/.."):
            raise VaultError(MemoryErrorCode.MEMORY_PATH_OUTSIDE_VAULT, "traversal")
        if rel.startswith("//") or rel.startswith("\\\\") or re.match(r"^[A-Za-z]:", relative_path or ""):
            raise VaultError(MemoryErrorCode.MEMORY_PATH_OUTSIDE_VAULT, "absolute/unc")
        if ":" in Path(rel).name:  # ADS
            raise VaultError(MemoryErrorCode.MEMORY_PATH_OUTSIDE_VAULT, "ads")
        top = rel.split("/", 1)[0]
        if top.upper() in DEVICE_NAMES:
            raise VaultError(MemoryErrorCode.MEMORY_PATH_OUTSIDE_VAULT, "device path")
        if top not in ALLOWED_TOP and top != ".jarvis-vault":
            raise VaultError(MemoryErrorCode.MEMORY_PATH_OUTSIDE_VAULT, f"folder not allowlisted: {top}")
        if ".obsidian" in rel.split("/"):
            raise VaultError(MemoryErrorCode.MEMORY_OPERATION_DENIED, ".obsidian blocked")
        candidate = (root / rel).resolve()
        try:
            candidate.relative_to(root.resolve())
        except ValueError as exc:
            raise VaultError(MemoryErrorCode.MEMORY_PATH_OUTSIDE_VAULT, "escape") from exc
        if _is_reparse_point(candidate) or _is_reparse_point(candidate.parent):
            # allow non-existing parents during create checks only via parent root chain
            if candidate.exists() and _is_reparse_point(candidate):
                raise VaultError(MemoryErrorCode.MEMORY_PATH_OUTSIDE_VAULT, "reparse/symlink")
        return candidate


def _is_reparse_point(path: Path) -> bool:
    try:
        if not path.exists():
            return False
        st = path.lstat()
        # Windows FILE_ATTRIBUTE_REPARSE_POINT ≈ 0x400; also detect symlink via is_symlink
        if path.is_symlink():
            return True
        return bool(getattr(st, "st_file_attributes", 0) & 0x400)
    except OSError:
        return False


VAULT_DIRS = [
    "Inbox",
    "Projects",
    "Decisions",
    "Procedures",
    "Ideas",
    "Summaries",
    "Daily",
    "Archive",
    "Jarvis",
    "Jarvis/Templates",
]
