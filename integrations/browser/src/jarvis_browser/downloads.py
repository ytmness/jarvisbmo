from __future__ import annotations

import hashlib
from pathlib import Path

EXECUTABLE_EXTENSIONS = frozenset(
    {".exe", ".msi", ".ps1", ".bat", ".cmd", ".scr", ".dll"}
)


def is_executable_filename(filename: str) -> bool:
    name = (filename or "").strip().lower()
    if not name:
        return False
    for ext in EXECUTABLE_EXTENSIONS:
        if name.endswith(ext):
            return True
    return False


def quarantine_dir(repo_root: Path, session_id: str) -> Path:
    path = (
        Path(repo_root)
        / "data"
        / "runtime"
        / "browser"
        / "downloads"
        / session_id
    )
    path.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def hash_file(path: Path, *, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()
