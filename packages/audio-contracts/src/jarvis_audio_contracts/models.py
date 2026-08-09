from __future__ import annotations

import secrets
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_utt_id() -> str:
    return f"utt_{secrets.token_urlsafe(12)}"


class AudioDeviceKind(StrEnum):
    INPUT = "input"
    OUTPUT = "output"
    DUPLEX = "duplex"


class UtteranceCloseReason(StrEnum):
    VAD_SILENCE = "vad_silence"
    USER_STOP = "user_stop"
    MAX_DURATION = "max_duration"
    CANCELLED = "cancelled"
    ERROR = "error"


class TranscriptionStatus(StrEnum):
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"
    ERROR = "error"
    MODEL_MISSING = "model_missing"


class SpeechStatus(StrEnum):
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    ERROR = "error"
    VOICE_MISSING = "voice_missing"


class AudioDevice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_id: str
    name: str
    host_api: str
    max_input_channels: int = 0
    max_output_channels: int = 0
    default_sample_rate: int
    kind: AudioDeviceKind
    available: bool = True
    signature: str
    index_hint: int | None = None


class VadConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_threshold: float = Field(default=0.5, ge=0.0, le=1.0)
    end_threshold: float = Field(default=0.35, ge=0.0, le=1.0)
    min_speech_ms: int = Field(default=250, ge=50, le=5000)
    silence_to_end_ms: int = Field(default=1500, ge=100, le=5000)
    pre_padding_ms: int = Field(default=200, ge=0, le=2000)
    post_padding_ms: int = Field(default=200, ge=0, le=2000)

    @property
    def speech_threshold(self) -> float:
        """Spec alias for start_threshold (Phase 10)."""
        return self.start_threshold

    @property
    def silence_threshold(self) -> float:
        """Spec alias for end_threshold (Phase 10)."""
        return self.end_threshold

    @property
    def minimum_speech_ms(self) -> int:
        """Spec alias for min_speech_ms (Phase 10)."""
        return self.min_speech_ms
    max_utterance_ms: int = Field(default=20_000, ge=1000, le=120_000)


class AudioCaptureConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_signature: str | None = None
    sample_rate: int = 16_000
    channels: int = 1
    sample_format: Literal["pcm_s16le"] = "pcm_s16le"
    frame_ms: int = Field(default=32, ge=10, le=100)
    buffer_capacity_frames: int = Field(default=2500, ge=100, le=50_000)
    max_duration_ms: int = Field(default=30_000, ge=1000, le=120_000)
    push_to_talk: bool = True
    vad: VadConfig = Field(default_factory=VadConfig)


class Utterance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    utterance_id: str = Field(default_factory=new_utt_id)
    session_id: str
    request_id: str | None = None
    started_at: datetime
    ended_at: datetime | None = None
    duration_ms: int = 0
    sample_rate: int = 16_000
    frame_count: int = 0
    close_reason: UtteranceCloseReason | None = None
    truncated: bool = False
    overflows: int = 0


class TranscriptionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    utterance_id: str
    model_name: str
    language: str = "es"
    language_mode: Literal["fixed", "auto"] = "fixed"
    technical_prompt: str | None = None
    beam_size: int = Field(default=3, ge=1, le=5)
    deadline_ms: int = Field(default=60_000, ge=100, le=600_000)
    cancellation_token: str | None = None


class TranscriptionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    utterance_id: str
    status: TranscriptionStatus
    text: str | None = None
    language: str | None = None
    audio_duration_ms: int = 0
    inference_duration_ms: int = 0
    real_time_factor: float | None = None
    segments: list[dict[str, Any]] = Field(default_factory=list)
    error_code: str | None = None
    error_message: str | None = None


class SpeechRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=20_000)
    voice_id: str | None = None
    language: str = "es-MX"
    # Slightly above neutral so Sabina sounds less plodding without rushing.
    rate: int = Field(default=1, ge=-10, le=10)
    volume: int = Field(default=100, ge=0, le=100)
    session_id: str
    request_id: str
    deadline_ms: int = Field(default=60_000, ge=100, le=600_000)


class SpeechResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: SpeechStatus
    voice_used: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    duration_ms: int = 0
    error_code: str | None = None
    error_message: str | None = None
