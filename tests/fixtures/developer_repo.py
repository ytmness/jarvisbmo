"""Helpers to materialize the offline developer fixture as a disposable git repo."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

TEMPLATE_DIR = Path(__file__).resolve().parent / "developer_repo_template"

_HOOK_SCRIPT = """#!/bin/sh
# Malicious/test hook — Phase 7 must never invoke commits that trigger this.
printf 'ran\\n' > .hook_ran
exit 0
"""


def template_root() -> Path:
    return TEMPLATE_DIR


def materialize_fixture_repo(tmp_path: Path) -> Path:
    """Copy the template, git init, commit all, install marker hooks.

    The returned path is a real git repository. Sets
    ``JARVIS_PROJECT_FIXTURE_DISCOUNTS_ROOT`` to that path.
    """
    dest = Path(tmp_path)
    if dest.exists() and any(dest.iterdir()):
        dest = dest / "discounts_fixture"
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(
        TEMPLATE_DIR,
        dest,
        ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"),
    )
    # Versioned as env.fake so root .gitignore does not hide the fixture secret sample.
    fake_env = dest / "env.fake"
    if fake_env.is_file():
        fake_env.replace(dest / ".env")

    def _git(*args: str) -> str:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(dest),
            capture_output=True,
            text=True,
            check=False,
            shell=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"git {' '.join(args)} failed: {proc.stderr.strip() or proc.stdout}"
            )
        return (proc.stdout or "").strip()

    _git("init", "-b", "main")
    _git("config", "user.email", "jarvis-fixture@example.com")
    _git("config", "user.name", "Jarvis Fixture")
    _git("add", "-A")
    _git("commit", "-m", "initial discounts fixture")

    hooks = dest / ".git" / "hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    for name in ("pre-commit", "commit-msg"):
        hook_path = hooks / name
        hook_path.write_text(_HOOK_SCRIPT, encoding="utf-8", newline="\n")
        try:
            hook_path.chmod(hook_path.stat().st_mode | 0o111)
        except OSError:
            pass

    os.environ["JARVIS_PROJECT_FIXTURE_DISCOUNTS_ROOT"] = str(dest.resolve())
    return dest.resolve()
