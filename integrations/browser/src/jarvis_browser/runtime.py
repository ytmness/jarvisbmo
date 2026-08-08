from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jarvis_browser_contracts.errors import BrowserError, BrowserErrorCode

EXPECTED_PLAYWRIGHT_VERSION = "1.61.0"


@dataclass(frozen=True)
class PlaywrightPin:
    package: str
    version: str
    browsers_path: Path
    metadata_dir: Path


def _simple_toml_value(text: str, key: str) -> str | None:
    m = re.search(rf'(?m)^\s*{re.escape(key)}\s*=\s*"([^"]+)"', text)
    return m.group(1) if m else None


def _simple_toml_path(text: str, key: str, default: str) -> str:
    # Prefer [paths] section values when present.
    paths_block = re.search(r"(?ms)^\s*\[paths\]\s*(.*?)(?=^\s*\[|\Z)", text)
    if paths_block:
        m = re.search(rf'(?m)^\s*{re.escape(key)}\s*=\s*"([^"]+)"', paths_block.group(1))
        if m:
            return m.group(1)
    return _simple_toml_value(text, key) or default


class PlaywrightRuntime:
    """Resolves the pinned Playwright Chromium install under the repo data tree."""

    def __init__(self, repo_root: Path) -> None:
        self.repo_root = Path(repo_root).resolve()
        self.pin = self._load_pin()
        self.expected_version = EXPECTED_PLAYWRIGHT_VERSION

    def _pin_path(self) -> Path:
        return self.repo_root / "config" / "toolchain" / "playwright.toml"

    def _load_pin(self) -> PlaywrightPin:
        pin_path = self._pin_path()
        if not pin_path.is_file():
            raise BrowserError(
                BrowserErrorCode.BROWSER_RUNTIME_NOT_INSTALLED,
                f"playwright.toml missing at {pin_path}",
            )
        text = pin_path.read_text(encoding="utf-8")
        package = _simple_toml_value(text, "package") or "playwright"
        version = _simple_toml_value(text, "version") or EXPECTED_PLAYWRIGHT_VERSION
        browsers_rel = _simple_toml_path(
            text, "browsers_path", "data/runtime/tools/playwright-browsers"
        )
        meta_rel = _simple_toml_path(
            text,
            "metadata_dir",
            "data/runtime/tools/playwright-browsers/metadata",
        )
        return PlaywrightPin(
            package=package,
            version=version,
            browsers_path=(self.repo_root / browsers_rel).resolve(),
            metadata_dir=(self.repo_root / meta_rel).resolve(),
        )

    @property
    def browsers_path(self) -> Path:
        return self.pin.browsers_path

    def _metadata(self) -> dict[str, Any]:
        meta_path = self.pin.metadata_dir / "install.json"
        if not meta_path.is_file():
            return {}
        try:
            return json.loads(meta_path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError):
            return {}

    def is_installed(self) -> bool:
        if not self.browsers_path.is_dir():
            return False
        # Prefer verified install metadata when present.
        meta = self._metadata()
        if meta:
            if meta.get("verified") is True:
                meta_version = str(meta.get("version") or "")
                if meta_version and meta_version != self.expected_version:
                    return False
                return True
            return False
        # Without metadata, require a non-empty browsers tree (still no global fallback).
        try:
            next(self.browsers_path.iterdir())
            return True
        except StopIteration:
            return False
        except OSError:
            return False

    def verify(self) -> None:
        if self.pin.version != self.expected_version:
            raise BrowserError(
                BrowserErrorCode.BROWSER_RUNTIME_NOT_INSTALLED,
                f"pin version {self.pin.version} != expected {self.expected_version}",
            )
        if not self.is_installed():
            raise BrowserError(
                BrowserErrorCode.BROWSER_RUNTIME_NOT_INSTALLED,
                f"Playwright Chromium not installed at {self.browsers_path}",
            )

    def status(self) -> dict[str, Any]:
        meta = self._metadata()
        installed = self.is_installed()
        return {
            "expected_version": self.expected_version,
            "installed": installed,
            "browsers_path": str(self.browsers_path),
            "verified": bool(meta.get("verified")) if meta else False,
            "personal_profile_used": False,
        }
