from __future__ import annotations

import os
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

SECRET_SUBSTR = (
    "CURSOR_API_KEY",
    "TOKEN",
    "PASSWORD",
    "SECRET",
    "CREDENTIAL",
    "AUTHORIZATION",
)


def _is_secret_key(key: str) -> bool:
    upper = key.upper()
    if upper == "CURSOR_API_KEY":
        return True
    return any(s in upper for s in SECRET_SUBSTR)


def build_minimal_browser_env(
    *,
    browsers_path: Path | None = None,
    base: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Return a scrubbed env suitable for launching Chromium via Playwright."""
    src = dict(base) if base is not None else dict(os.environ)
    system_root = src.get("SystemRoot") or src.get("WINDIR") or r"C:\Windows"
    temp = src.get("TEMP") or src.get("TMP") or str(Path.cwd())
    path_parts = [
        str(Path(system_root) / "System32"),
        str(system_root),
    ]
    existing_path = src.get("PATH") or src.get("Path") or ""
    if existing_path:
        path_parts.append(existing_path)

    env: dict[str, str] = {
        "SystemRoot": system_root,
        "WINDIR": system_root,
        "TEMP": temp,
        "TMP": temp,
        "PATH": os.pathsep.join(path_parts),
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
    }
    for key in (
        "USERPROFILE",
        "HOMEDRIVE",
        "HOMEPATH",
        "HOME",
        "USERNAME",
        "USERDOMAIN",
        "APPDATA",
        "LOCALAPPDATA",
        "COMPUTERNAME",
        "NUMBER_OF_PROCESSORS",
        "PROCESSOR_ARCHITECTURE",
        "PATHEXT",
        "COMSPEC",
        "DISPLAY",
        "LANG",
        "LC_ALL",
    ):
        if key in src and src[key]:
            env[key] = src[key]

    if browsers_path is not None:
        env["PLAYWRIGHT_BROWSERS_PATH"] = str(browsers_path)

    # Explicitly drop secrets even if copied from base accidentally.
    for key in list(env):
        if _is_secret_key(key):
            del env[key]

    assert "CURSOR_API_KEY" not in env
    return env


@contextmanager
def scrub_process_env_secrets() -> Iterator[dict[str, str | None]]:
    """Temporarily remove secret-bearing keys from os.environ around Playwright start."""
    removed: dict[str, str | None] = {}
    for key in list(os.environ):
        if _is_secret_key(key):
            removed[key] = os.environ.pop(key, None)
    try:
        yield removed
    finally:
        restore_process_env(removed)


def restore_process_env(saved: Mapping[str, Any]) -> None:
    for key, value in saved.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = str(value)
