from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

import yaml

from jarvis_vision_contracts.errors import VisionError, VisionErrorCode


@dataclass
class VisualBudgets:
    max_image_dimension: int = 1280
    max_image_bytes: int = 2_000_000
    max_visual_requests_per_session: int = 20
    min_visual_request_interval_ms: int = 2000
    max_frequency_hz: float = 0.5
    tmp_root: str = "data/runtime/vision/tmp"
    max_captures_per_session: int = 20
    max_ai_releases_per_session: int = 5

    @classmethod
    def load(cls, path: Path | str | None = None) -> VisualBudgets:
        if path is None:
            return cls()
        p = Path(path)
        if not p.is_file():
            return cls()
        raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict):
            return cls()
        session = raw.get("session_budgets") or {}
        if not isinstance(session, dict):
            session = {}
        return cls(
            max_image_dimension=int(raw.get("max_image_dimension", 1280)),
            max_image_bytes=int(raw.get("max_image_bytes", 2_000_000)),
            max_visual_requests_per_session=int(raw.get("max_visual_requests_per_session", 20)),
            min_visual_request_interval_ms=int(raw.get("min_visual_request_interval_ms", 2000)),
            max_frequency_hz=float(raw.get("max_frequency_hz", 0.5)),
            tmp_root=str(raw.get("tmp_root", "data/runtime/vision/tmp")),
            max_captures_per_session=int(session.get("max_captures_per_session", 20)),
            max_ai_releases_per_session=int(session.get("max_ai_releases_per_session", 5)),
        )


@dataclass
class _SessionBudgetState:
    request_count: int = 0
    capture_count: int = 0
    ai_release_count: int = 0
    last_request_at: float = 0.0


class VisualBudgetTracker:
    def __init__(self, budgets: VisualBudgets | None = None) -> None:
        self.budgets = budgets or VisualBudgets()
        self._sessions: dict[str, _SessionBudgetState] = {}

    def check_request(self, session_id: str) -> None:
        state = self._sessions.setdefault(session_id, _SessionBudgetState())
        now = time.monotonic()
        if state.request_count >= self.budgets.max_visual_requests_per_session:
            raise VisionError(
                VisionErrorCode.VISUAL_RATE_LIMIT_EXCEEDED,
                "visual request session budget exceeded",
            )
        if state.last_request_at:
            elapsed_ms = (now - state.last_request_at) * 1000.0
            if elapsed_ms < self.budgets.min_visual_request_interval_ms:
                raise VisionError(
                    VisionErrorCode.VISUAL_RATE_LIMIT_EXCEEDED,
                    "min visual request interval not met",
                )
        state.request_count += 1
        state.last_request_at = now

    def check_capture(self, session_id: str) -> None:
        state = self._sessions.setdefault(session_id, _SessionBudgetState())
        if state.capture_count >= self.budgets.max_captures_per_session:
            raise VisionError(
                VisionErrorCode.VISUAL_RATE_LIMIT_EXCEEDED,
                "capture session budget exceeded",
            )
        state.capture_count += 1

    def check_ai_release(self, session_id: str) -> None:
        state = self._sessions.setdefault(session_id, _SessionBudgetState())
        if state.ai_release_count >= self.budgets.max_ai_releases_per_session:
            raise VisionError(
                VisionErrorCode.VISUAL_RATE_LIMIT_EXCEEDED,
                "AI release session budget exceeded",
            )
        state.ai_release_count += 1

    def check_image_size(self, byte_count: int, *, max_dimension: int | None = None) -> None:
        if byte_count > self.budgets.max_image_bytes:
            raise VisionError(
                VisionErrorCode.IMAGE_TOO_LARGE,
                f"image exceeds max bytes ({byte_count} > {self.budgets.max_image_bytes})",
            )
        if max_dimension is not None and max_dimension > self.budgets.max_image_dimension:
            raise VisionError(
                VisionErrorCode.IMAGE_TOO_LARGE,
                f"requested dimension exceeds budget ({max_dimension})",
            )
