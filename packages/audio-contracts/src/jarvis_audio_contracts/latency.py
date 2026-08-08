"""Voice turn latency instrumentation (speech_end → first_audio is the primary metric)."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class LatencyTrace:
    """In-memory span recorder for a single voice turn."""

    session_id: str
    turn_id: str
    _marks: dict[str, float] = field(default_factory=dict)
    spans_ms: dict[str, float] = field(default_factory=dict)
    route: str | None = None
    intent: str | None = None
    state: str | None = None

    def mark(self, name: str) -> None:
        self._marks[name] = time.perf_counter()

    def has(self, name: str) -> bool:
        return name in self._marks

    def span(self, name: str, start: str, end: str) -> float | None:
        if start not in self._marks or end not in self._marks:
            return None
        ms = (self._marks[end] - self._marks[start]) * 1000.0
        self.spans_ms[name] = round(ms, 2)
        return self.spans_ms[name]

    def finalize(self) -> dict[str, Any]:
        # Primary perceived latency
        self.span("speech_end_to_first_audio_ms", "speech_end", "tts_first_audio")
        self.span("speech_end_to_transcript", "speech_end", "transcription_end")
        self.span("speech_end_to_route", "speech_end", "routing_end")
        self.span("speech_end_to_first_token", "speech_end", "ai_first_token")
        # Alias used by older cursors / docs
        if "ai_first_token" not in self._marks and "cursor_first_token" in self._marks:
            self._marks["ai_first_token"] = self._marks["cursor_first_token"]
            self.span("speech_end_to_first_token", "speech_end", "ai_first_token")
        self.span("transcription_ms", "transcription_start", "transcription_end")
        self.span("routing_ms", "routing_start", "routing_end")
        self.span("cursor_first_token_ms", "ai_start", "ai_first_token")
        if "cursor_first_token_ms" not in self.spans_ms:
            self.span("cursor_first_token_ms", "ai_start", "cursor_first_token")
        self.span("tts_to_complete_ms", "tts_first_audio", "tts_complete")
        self.span("total_perceived_ms", "speech_end", "tts_complete")
        self.span("total_turn_latency_ms", "wake", "tts_complete")
        if "total_turn_latency_ms" not in self.spans_ms:
            self.span("total_turn_latency_ms", "speech_start", "tts_complete")
        # Fast-path action metrics
        self.span("speech_end_to_action_started_ms", "speech_end", "action_started")
        self.span("speech_end_to_action_verified_ms", "speech_end", "action_verified")
        self.span("action_started_to_verified_ms", "action_started", "action_verified")
        if "wake" in self._marks and "speech_start" in self._marks:
            self.span("wake_to_speech_ms", "wake", "speech_start")
        if "first_tts_chunk_ready" in self._marks:
            self.span("speech_end_to_first_tts_chunk_ms", "speech_end", "first_tts_chunk_ready")
        return {
            "session_id": self.session_id,
            "turn_id": self.turn_id,
            "route": self.route,
            "intent": self.intent,
            "state": self.state,
            "spans_ms": dict(self.spans_ms),
            "speech_end_to_first_audio_ms": self.spans_ms.get("speech_end_to_first_audio_ms"),
            "speech_end_to_transcript": self.spans_ms.get("speech_end_to_transcript"),
            "speech_end_to_route": self.spans_ms.get("speech_end_to_route"),
            "speech_end_to_first_token": self.spans_ms.get("speech_end_to_first_token"),
            "total_perceived_ms": self.spans_ms.get("total_perceived_ms"),
            "total_turn_latency_ms": self.spans_ms.get("total_turn_latency_ms"),
        }

    def persist(self, db: Any) -> None:
        if db is None or not hasattr(db, "record_audio_metric"):
            return
        summary = self.finalize()
        for name, value in summary["spans_ms"].items():
            try:
                db.record_audio_metric(self.session_id, name, float(value))
            except Exception:
                pass
