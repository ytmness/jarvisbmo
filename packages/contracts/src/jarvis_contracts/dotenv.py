"""Load repo-root .env into os.environ. Never logs values. Does not override existing vars."""

from __future__ import annotations

import os
from pathlib import Path


def parse_dotenv(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.lower().startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if not key or key.startswith("#"):
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        out[key] = value
    return out


def load_local_dotenv(*, root: Path | None = None, force: bool = False) -> Path | None:
    """Apply `.env` next to the repo root (or cwd). Skip under pytest unless force=True."""
    if not force and os.environ.get("PYTEST_CURRENT_TEST"):
        return None
    seen: list[Path] = []
    for candidate in ((root / ".env") if root is not None else None, Path.cwd() / ".env"):
        if candidate is None:
            continue
        path = candidate.resolve()
        if path in seen or not path.is_file():
            continue
        seen.append(path)
        parsed = parse_dotenv(path.read_text(encoding="utf-8"))
        for key, value in parsed.items():
            if key not in os.environ:
                os.environ[key] = value
        return path
    return None
