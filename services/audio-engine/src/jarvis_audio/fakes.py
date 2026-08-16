"""Deterministic fakes for unit/integration tests without hardware or models."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from jarvis_audio_contracts.models import (
    AudioCaptureConfig,
    AudioDevice,
    AudioDeviceKind,
    SpeechRequest,
    SpeechResult,
    SpeechStatus,
    TranscriptionRequest,
    TranscriptionResult,
    TranscriptionStatus,
    VadConfig,
    utc_now,
)


class FakeDeviceEnumerator:
    def __init__(self) -> None:
        self.devices = [
            AudioDevice(
                device_id="dev_in_1",
                name="Fake Mic",
                host_api="fake",
                max_input_channels=1,
                max_output_channels=0,
                default_sample_rate=16000,
                kind=AudioDeviceKind.INPUT,
                signature="fake|Fake Mic|in1|16000",
                index_hint=0,
            ),
            AudioDevice(
                device_id="dev_out_1",
                name="Fake Speakers",
                host_api="fake",
                max_input_channels=0,
                max_output_channels=2,
                default_sample_rate=16000,
                kind=AudioDeviceKind.OUTPUT,
                signature="fake|Fake Speakers|out2|16000",
                index_hint=1,
            ),
        ]

    def list_devices(self) -> list[AudioDevice]:
        return list(self.devices)

    def resolve(self, signature: str | None) -> AudioDevice | None:
        if signature is None:
            return next(d for d in self.devices if d.kind == AudioDeviceKind.INPUT)
        for d in self.devices:
            if d.signature == signature:
                return d
        return None


class FakeCapture:
    def __init__(self, frames: list[np.ndarray] | None = None) -> None:
        self._frames = frames or []
        self._running = False
        self.overflow_count = 0

    async def start(self, config: AudioCaptureConfig, device: AudioDevice) -> None:
        self._running = True

    async def stop(self) -> None:
        self._running = False

    async def cancel(self) -> None:
        self._running = False

    async def frames(self):
        for frame in self._frames:
            if not self._running:
                break
            yield frame
            await asyncio.sleep(0)


class EnergyVad:
    """Simple energy VAD used as deterministic default/fake and fallback."""

    def __init__(self) -> None:
        self._in_speech = False
        self._speech_ms = 0
        self._silence_ms = 0

    def reset(self) -> None:
        self._in_speech = False
        self._speech_ms = 0
        self._silence_ms = 0

    def process_frame(self, frame: np.ndarray, sample_rate: int, config: VadConfig) -> dict:
        frame_ms = int(1000 * len(frame) / sample_rate)
        energy = float(np.sqrt(np.mean(np.square(frame.astype(np.float32)))))
        # int16 PCM normalized approx; silence ~0, speech synthetic ~0.1+
        speaking = energy > 0.02
        event = None
        if speaking:
            self._silence_ms = 0
            self._speech_ms += frame_ms
            if not self._in_speech and self._speech_ms >= config.min_speech_ms:
                self._in_speech = True
                event = "speech_started"
        else:
            if self._in_speech:
                self._silence_ms += frame_ms
                if self._silence_ms >= config.silence_to_end_ms:
                    self._in_speech = False
                    event = "speech_ended"
                    self._speech_ms = 0
                    self._silence_ms = 0
            else:
                self._speech_ms = 0
        return {
            "in_speech": self._in_speech,
            "energy": energy,
            "event": event,
            "speech_ms": self._speech_ms,
            "silence_ms": self._silence_ms,
        }


class FakeTranscriber:
    def __init__(self, text: str = "hola jarvis", texts: list[str] | None = None) -> None:
        self.texts = list(texts) if texts is not None else [text]
        self.text = self.texts[0]
        self.calls = 0

    async def transcribe(
        self,
        audio: np.ndarray,
        sample_rate: int,
        request: TranscriptionRequest,
    ) -> TranscriptionResult:
        idx = min(self.calls, len(self.texts) - 1)
        self.calls += 1
        await asyncio.sleep(0.01)
        dur_ms = int(1000 * len(audio) / sample_rate) if sample_rate else 0
        return TranscriptionResult(
            utterance_id=request.utterance_id,
            status=TranscriptionStatus.COMPLETED,
            text=self.texts[idx],
            language=request.language,
            audio_duration_ms=dur_ms,
            inference_duration_ms=10,
            real_time_factor=0.01 if dur_ms else None,
        )


class FakeSpeech:
    def __init__(self, duration_s: float = 2.0) -> None:
        self.spoken: list[str] = []
        self.stopped = False
        self._busy = False
        self.duration_s = duration_s

    def list_voices(self) -> list[dict]:
        return [
            {"voice_id": "sabina", "name": "Microsoft Sabina Desktop", "language": "es-MX"},
            {"voice_id": "zira", "name": "Microsoft Zira Desktop", "language": "en-US"},
        ]

    async def speak(self, request: SpeechRequest) -> SpeechResult:
        self.stopped = False
        self._busy = True
        started = utc_now()
        steps = max(1, int(self.duration_s / 0.02))
        for _ in range(steps):
            if self.stopped:
                self._busy = False
                return SpeechResult(
                    status=SpeechStatus.CANCELLED,
                    voice_used=request.voice_id or "sabina",
                    started_at=started,
                    finished_at=utc_now(),
                    duration_ms=50,
                )
            await asyncio.sleep(0.02)
        self.spoken.append(request.text)
        self._busy = False
        return SpeechResult(
            status=SpeechStatus.COMPLETED,
            voice_used=request.voice_id or "sabina",
            started_at=started,
            finished_at=utc_now(),
            duration_ms=int(self.duration_s * 1000),
        )

    async def stop(self) -> None:
        self.stopped = True

    async def synthesize_to_wav(self, text: str, path: Path, voice_id: str | None = None) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Minimal valid empty-ish wav header would be needed; write marker file for tests.
        path.write_bytes(b"RIFF....WAVEfmt ")
        return path


class FakeModelManager:
    def __init__(self, ready: set[str] | None = None, root: Path | None = None) -> None:
        self.ready = set(ready or {"tiny"})
        self.root = root or Path("data/models/whisper")
        self.installed: list[str] = []

    def list_models(self) -> list[dict]:
        return [{"name": n, "verified": True, "path": str(self.root / n)} for n in sorted(self.ready)]

    def install(self, name: str) -> dict:
        self.ready.add(name)
        self.installed.append(name)
        (self.root / name).mkdir(parents=True, exist_ok=True)
        return {"name": name, "status": "installed"}

    def verify(self, name: str) -> dict:
        return {"name": name, "verified": name in self.ready}

    def remove(self, name: str) -> None:
        self.ready.discard(name)

    def model_path(self, name: str) -> Path:
        return self.root / name

    def is_ready(self, name: str) -> bool:
        return name in self.ready


@dataclass
class FakeRealtimePcmSource:
    """Scriptable PCM source — no hardware, no Gemini."""

    pending: list[tuple[bytes, int]] = field(default_factory=list)
    sample_rate_hz: int = 16_000
    hold_open: bool = True
    started: bool = False
    stopped: bool = False
    released: bool = False
    sent: list[tuple[bytes, int]] = field(default_factory=list)
    _queue: asyncio.Queue[tuple[bytes, int] | None] = field(default_factory=asyncio.Queue)

    async def start(self) -> None:
        self.started = True
        self.stopped = False
        self.released = False
        for item in self.pending:
            await self._queue.put(item)
        if not self.hold_open:
            await self._queue.put(None)

    def push(self, pcm: bytes, sample_rate_hz: int | None = None) -> None:
        self._queue.put_nowait((pcm, int(sample_rate_hz or self.sample_rate_hz)))

    def chunks(self) -> AsyncIterator[tuple[bytes, int]]:
        return self._iter()

    async def _iter(self) -> AsyncIterator[tuple[bytes, int]]:
        while True:
            item = await self._queue.get()
            if item is None:
                break
            self.sent.append(item)
            yield item

    async def stop(self) -> None:
        if self.stopped:
            return
        self.stopped = True
        try:
            self._queue.put_nowait(None)
        except asyncio.QueueFull:
            pass

    async def release(self) -> None:
        await self.stop()
        self.released = True


@dataclass
class FakeRealtimePcmPlaybackSink:
    """Records assistant PCM in RAM. Accepts writes after clear/stop until release."""

    chunks: list[tuple[bytes, int]] = field(default_factory=list)
    write_times: list[float] = field(default_factory=list)
    first_write_monotonic: float | None = None
    playing: bool = False
    stopped: bool = False
    released: bool = False
    cleared_count: int = 0

    async def write(self, pcm: bytes, *, sample_rate_hz: int) -> None:
        if self.released or not pcm:
            return
        self.stopped = False
        now = time.monotonic()
        if self.first_write_monotonic is None:
            self.first_write_monotonic = now
        self.write_times.append(now)
        self.chunks.append((bytes(pcm), int(sample_rate_hz)))
        self.playing = True

    async def clear(self) -> None:
        self.chunks.clear()
        self.playing = False
        self.cleared_count += 1

    async def stop(self) -> None:
        self.stopped = True
        self.playing = False

    async def release(self) -> None:
        await self.stop()
        self.released = True

    @property
    def pcm(self) -> bytes:
        return b"".join(chunk for chunk, _rate in self.chunks)
