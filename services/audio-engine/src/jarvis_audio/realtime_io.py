"""Realtime PCM source/sink — devices only. No Gemini, no ToolBroker."""

from __future__ import annotations

import asyncio
import collections
import threading
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

import numpy as np

from jarvis_audio.pcm import resample_pcm_s16le
from jarvis_audio.ports import CapturePort, DeviceEnumeratorPort
from jarvis_audio_contracts.models import AudioCaptureConfig, AudioDevice, AudioDeviceKind

LIVE_CAPTURE_QUEUE_FRAMES = 16
LIVE_PLAYBACK_MAX_BYTES = 24_000 * 2 * 4  # ~4 s of 24 kHz mono s16le
GEMINI_OUTPUT_RATE_HZ = 24_000


@runtime_checkable
class RealtimePcmSource(Protocol):
    async def start(self) -> None: ...

    def chunks(self) -> AsyncIterator[tuple[bytes, int]]: ...

    async def stop(self) -> None: ...

    async def release(self) -> None: ...


@runtime_checkable
class RealtimePcmPlaybackSink(Protocol):
    async def write(self, pcm: bytes, *, sample_rate_hz: int) -> None: ...

    async def clear(self) -> None: ...

    async def stop(self) -> None: ...

    async def release(self) -> None: ...


@dataclass
class CaptureRealtimePcmSource:
    """Continuous CapturePort → PCM bytes. Bounded queue; drop oldest on overflow."""

    capture: CapturePort
    devices: DeviceEnumeratorPort | None = None
    device: AudioDevice | None = None
    config: AudioCaptureConfig | None = None
    max_queue_frames: int = LIVE_CAPTURE_QUEUE_FRAMES
    overflow_drops: int = 0
    started: bool = False
    stopped: bool = False
    released: bool = False
    sample_rate_hz: int = 16_000
    _task: asyncio.Task[None] | None = field(default=None, init=False, repr=False)
    _queue: asyncio.Queue[tuple[bytes, int] | None] | None = field(default=None, init=False, repr=False)

    async def start(self) -> None:
        cfg = self.config or AudioCaptureConfig(
            sample_rate=self.sample_rate_hz,
            buffer_capacity_frames=max(100, int(self.max_queue_frames)),
            push_to_talk=False,
        )
        self.sample_rate_hz = int(cfg.sample_rate)
        device = self.device
        if device is None and self.devices is not None:
            device = self.devices.resolve(cfg.device_signature)
        if device is None:
            raise RuntimeError("microphone unavailable")
        self._queue = asyncio.Queue(maxsize=self.max_queue_frames)
        await self.capture.start(cfg, device)
        self.started = True
        self.stopped = False
        self.released = False
        self._task = asyncio.create_task(self._pump_capture(), name="jarvis-live-capture")

    async def _pump_capture(self) -> None:
        q = self._queue
        if q is None:
            return
        try:
            async for frame in self.capture.frames():
                if self.stopped:
                    break
                if isinstance(frame, np.ndarray):
                    pcm = np.ascontiguousarray(frame, dtype=np.int16).tobytes()
                else:
                    pcm = bytes(frame)
                item = (pcm, self.sample_rate_hz)
                if q.full():
                    try:
                        q.get_nowait()
                        self.overflow_drops += 1
                    except asyncio.QueueEmpty:
                        pass
                try:
                    q.put_nowait(item)
                except asyncio.QueueFull:
                    try:
                        q.get_nowait()
                        self.overflow_drops += 1
                    except asyncio.QueueEmpty:
                        pass
                    try:
                        q.put_nowait(item)
                    except asyncio.QueueFull:
                        self.overflow_drops += 1
        finally:
            try:
                q.put_nowait(None)
            except asyncio.QueueFull:
                pass

    def chunks(self) -> AsyncIterator[tuple[bytes, int]]:
        return self._iter_chunks()

    async def _iter_chunks(self) -> AsyncIterator[tuple[bytes, int]]:
        q = self._queue
        if q is None:
            return
        while True:
            item = await q.get()
            if item is None:
                break
            yield item

    async def stop(self) -> None:
        if self.stopped:
            return
        self.stopped = True
        try:
            await self.capture.stop()
        except Exception:
            pass
        task = self._task
        self._task = None
        if task is not None:
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass
        if self._queue is not None:
            try:
                self._queue.put_nowait(None)
            except asyncio.QueueFull:
                pass

    async def release(self) -> None:
        await self.stop()
        self.released = True


@dataclass
class SoundDevicePcmPlaybackSink:
    """WASAPI/PortAudio OutputStream for Gemini pcm_s16le @ 24 kHz. RAM-only buffer."""

    device: AudioDevice | None = None
    sample_rate_hz: int = GEMINI_OUTPUT_RATE_HZ
    max_bytes: int = LIVE_PLAYBACK_MAX_BYTES
    started: bool = False
    stopped: bool = False
    released: bool = False
    playing: bool = False
    first_write_monotonic: float | None = None
    _buf: collections.deque[bytes] = field(default_factory=collections.deque)
    _queued_bytes: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _stream: object | None = None
    _epoch: int = 0
    _prebuf_ready: bool = False
    _hold_until: float = 0.0

    async def write(self, pcm: bytes, *, sample_rate_hz: int) -> None:
        if self.released or not pcm:
            return
        self.stopped = False
        rate = int(sample_rate_hz or self.sample_rate_hz)
        wire = pcm if rate == self.sample_rate_hz else resample_pcm_s16le(pcm, rate, self.sample_rate_hz)
        if not self.started:
            self._open()
        if self.first_write_monotonic is None:
            self.first_write_monotonic = time.monotonic()
        prebuf = int(self.sample_rate_hz * 2 * 0.04)
        with self._lock:
            if self._queued_bytes + len(wire) > self.max_bytes:
                return
            self._buf.append(wire)
            self._queued_bytes += len(wire)
            if self._queued_bytes >= prebuf:
                self._prebuf_ready = True
                self.playing = True
            self._hold_until = 0.0

    async def clear(self) -> None:
        with self._lock:
            self._buf.clear()
            self._queued_bytes = 0
            self.playing = False
            self._prebuf_ready = False
            self._hold_until = 0.0
            self._epoch += 1

    async def stop(self) -> None:
        self.stopped = True
        with self._lock:
            self._buf.clear()
            self._queued_bytes = 0
            self.playing = False
            self._prebuf_ready = False
            self._hold_until = 0.0

    async def release(self) -> None:
        await self.stop()
        self.released = True
        stream = self._stream
        self._stream = None
        self.started = False
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass

    def _open(self) -> None:
        import sounddevice as sd

        idx = None if self.device is None else self.device.index_hint

        def callback(outdata, frames, _time_info, _status):  # noqa: ANN001
            needed = int(frames)
            got = np.zeros(needed, dtype=np.int16)
            filled = 0
            with self._lock:
                if not self._prebuf_ready:
                    self.playing = False
                    outdata.fill(0)
                    return
                while filled < needed and self._buf:
                    chunk = self._buf[0]
                    samples = np.frombuffer(chunk, dtype=np.int16)
                    take = min(needed - filled, int(samples.shape[0]))
                    got[filled : filled + take] = samples[:take]
                    if take < int(samples.shape[0]):
                        rest = samples[take:].tobytes()
                        self._buf[0] = rest
                        self._queued_bytes -= take * 2
                    else:
                        self._buf.popleft()
                        self._queued_bytes -= len(chunk)
                    filled += take
                if filled > 0 or self._buf:
                    self._queued_bytes = sum(len(c) for c in self._buf)
                    self.playing = True
                    self._hold_until = 0.0
                else:
                    self._queued_bytes = 0
                    now = time.monotonic()
                    if self._hold_until <= 0:
                        self._hold_until = now + 0.55
                    self.playing = now < self._hold_until
                    if not self.playing:
                        self._prebuf_ready = False
            if outdata.ndim == 2:
                outdata[:needed, 0] = got
            else:
                outdata[:needed] = got

        self._stream = sd.OutputStream(
            samplerate=self.sample_rate_hz,
            channels=1,
            dtype="int16",
            blocksize=int(self.sample_rate_hz * 0.02),
            device=idx,
            callback=callback,
        )
        self._stream.start()
        self.started = True


def resolve_output_device(enumerator: DeviceEnumeratorPort, signature: str | None = None) -> AudioDevice | None:
    devices = enumerator.list_devices()
    if signature:
        for d in devices:
            if d.signature == signature:
                return d
    try:
        import sounddevice as sd

        pair = sd.default.device
        default_out = pair[1] if isinstance(pair, (list, tuple)) else None
        if default_out is not None and int(default_out) >= 0:
            for d in devices:
                if d.index_hint == int(default_out) and (
                    d.max_output_channels > 0 or d.kind in {AudioDeviceKind.OUTPUT, AudioDeviceKind.DUPLEX}
                ):
                    return d
    except Exception:
        pass
    for d in devices:
        if d.max_output_channels > 0 or d.kind in {AudioDeviceKind.OUTPUT, AudioDeviceKind.DUPLEX}:
            return d
    return None
