"""Nominal startup modes for interactive / production-like / test / diagnostic."""

from __future__ import annotations

import os
from typing import Any


def resolve_startup_mode(ctx: Any | None = None) -> str:
    """Return production-like | test | diagnostic | development.

    Explicit JARVIS_STARTUP_MODE wins. Otherwise infer from Environment /
    pytest / diagnostic flags so interactive sessions cannot confuse fake planes
    with production-like runs.
    """
    explicit = (os.environ.get("JARVIS_STARTUP_MODE") or "").strip().lower()
    if explicit in {"production-like", "production", "prod"}:
        return "production-like"
    if explicit in {"test", "pytest"}:
        return "test"
    if explicit in {"diagnostic", "diag"}:
        return "diagnostic"
    if explicit in {"development", "dev"}:
        return "development"

    if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("JARVIS_FORCE_TEST"):
        return "test"
    if os.environ.get("JARVIS_DIAGNOSTIC", "").strip().lower() in {"1", "true", "yes"}:
        return "diagnostic"

    env_name = None
    if ctx is not None:
        cfg = getattr(ctx, "config", None)
        env = getattr(cfg, "environment", None)
        env_name = getattr(env, "value", None) or (str(env) if env else None)
    if env_name and "test" in env_name.lower():
        return "test"
    if env_name and "prod" in env_name.lower():
        return "production-like"
    # Default for jarvis-interactive / local servers.
    return "development"
