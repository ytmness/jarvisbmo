from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Protocol

import numpy as np

from jarvis_audio_contracts.models import (
    AudioCaptureConfig,
    AudioDevice,
    SpeechRequest,
    SpeechResult,
    TranscriptionRequest,
    TranscriptionResult,
    Utterance,
    VadConfig,
)


class DeviceEnumeratorPort(Protocol):
    def list_devices(self) -> list[AudioDevice]: ...

    def resolve(self, signature: str | None) -> AudioDevice | None: ...


class CapturePort(Protocol):
    async def start(self, config: AudioCaptureConfig, device: AudioDevice) -> None: ...

    async def stop(self) -> None: ...

    async def cancel(self) -> None: ...

    def frames(self) -> AsyncIterator[np.ndarray]: ...

    @property
    def overflow_count(self) -> int: ...


class VadPort(Protocol):
    def reset(self) -> None: ...

    def process_frame(self, frame: np.ndarray, sample_rate: int, config: VadConfig) -> dict: ...


class TranscriberPort(Protocol):
    async def transcribe(
        self,
        audio: np.ndarray,
        sample_rate: int,
        request: TranscriptionRequest,
    ) -> TranscriptionResult: ...


class SpeechPort(Protocol):
    def list_voices(self) -> list[dict]: ...

    async def speak(self, request: SpeechRequest) -> SpeechResult: ...

    async def stop(self) -> None: ...

    async def synthesize_to_wav(self, text: str, path: Path, voice_id: str | None = None) -> Path: ...


class ModelManagerPort(Protocol):
    def list_models(self) -> list[dict]: ...

    def install(self, name: str) -> dict: ...

    def verify(self, name: str) -> dict: ...

    def remove(self, name: str) -> None: ...

    def model_path(self, name: str) -> Path: ...

    def is_ready(self, name: str) -> bool: ...
