from __future__ import annotations

import asyncio
import hashlib
from typing import Any

import numpy as np

from jarvis_audio.capture.ring_buffer import RingBuffer
from jarvis_audio_contracts.models import AudioCaptureConfig, AudioDevice, AudioDeviceKind


def device_signature(name: str, host_api: str, max_in: int, max_out: int, rate: float) -> str:
    raw = f"{host_api}|{name}|in{max_in}|out{max_out}|{int(rate)}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16] + ":" + raw


class SoundDeviceEnumerator:
    def list_devices(self) -> list[AudioDevice]:
        import sounddevice as sd

        hostapis = sd.query_hostapis()
        devices = sd.query_devices()
        out: list[AudioDevice] = []
        for idx, d in enumerate(devices):
            host = hostapis[d["hostapi"]]["name"] if d["hostapi"] < len(hostapis) else "unknown"
            max_in = int(d["max_input_channels"])
            max_out = int(d["max_output_channels"])
            if max_in <= 0 and max_out <= 0:
                continue
            if max_in > 0 and max_out > 0:
                kind = AudioDeviceKind.DUPLEX
            elif max_in > 0:
                kind = AudioDeviceKind.INPUT
            else:
                kind = AudioDeviceKind.OUTPUT
            sig = device_signature(d["name"], host, max_in, max_out, d["default_samplerate"])
            out.append(
                AudioDevice(
                    device_id=f"sd_{idx}",
                    name=d["name"],
                    host_api=host,
                    max_input_channels=max_in,
                    max_output_channels=max_out,
                    default_sample_rate=int(d["default_samplerate"]),
                    kind=kind,
                    available=True,
                    signature=sig,
                    index_hint=idx,
                )
            )
        return out

    def resolve(self, signature: str | None) -> AudioDevice | None:
        devices = self.list_devices()
        if signature:
            for d in devices:
                if d.signature == signature:
                    return d
        default_in = _sounddevice_default_index(input_device=True)
        if default_in is not None:
            for d in devices:
                if d.index_hint == default_in and d.max_input_channels > 0:
                    return d
        for d in devices:
            if d.max_input_channels > 0:
                return d
        return None


def _sounddevice_default_index(*, input_device: bool) -> int | None:
    try:
        import sounddevice as sd

        pair = sd.default.device
        idx = pair[0] if input_device else pair[1]
        if idx is None or int(idx) < 0:
            return None
        return int(idx)
    except Exception:
        return None


class SoundDeviceCapture:
    def __init__(self) -> None:
        self._buffer: RingBuffer | None = None
        self._stream = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._queue: asyncio.Queue[np.ndarray | None] | None = None
        self.overflow_count = 0
        self._event_sink = None

    def set_event_sink(self, sink) -> None:
        self._event_sink = sink

    async def start(self, config: AudioCaptureConfig, device: AudioDevice) -> None:
        import sounddevice as sd

        self._buffer = RingBuffer(config.buffer_capacity_frames)
        self._loop = asyncio.get_running_loop()
        self._queue = asyncio.Queue(maxsize=config.buffer_capacity_frames)
        self.overflow_count = 0
        frame_samples = int(config.sample_rate * config.frame_ms / 1000)
        idx = device.index_hint

        def callback(indata, frames, time_info, status):  # noqa: ANN001
            # Callback must only copy frames — no VAD/STT/IO/logging.
            if self._buffer is None or self._loop is None or self._queue is None:
                return
            # RawInputStream hands over a CFFI buffer, not an ndarray.
            if isinstance(indata, np.ndarray):
                mono = np.array(indata[:, 0] if indata.ndim > 1 else indata, copy=True)
            else:
                mono = np.frombuffer(bytes(indata), dtype=np.int16).copy()
            if mono.dtype != np.int16:
                # sounddevice float32 [-1,1] → int16
                mono = np.clip(mono, -1.0, 1.0)
                mono = (mono * 32767.0).astype(np.int16)
            ok = self._buffer.push(mono)
            if not ok:
                self.overflow_count += 1
                if self._event_sink is not None:
                    self._loop.call_soon_threadsafe(self._event_sink, "audio.buffer.overflow")
            try:
                self._loop.call_soon_threadsafe(self._queue.put_nowait, mono)
            except asyncio.QueueFull:
                self.overflow_count += 1

        self._stream = sd.RawInputStream(
            samplerate=config.sample_rate,
            channels=1,
            dtype="int16",
            blocksize=frame_samples,
            device=idx,
            callback=callback,
        )
        self._stream.start()

    async def stop(self) -> None:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        if self._queue is not None:
            await self._queue.put(None)

    async def cancel(self) -> None:
        await self.stop()

    async def frames(self):
        assert self._queue is not None
        while True:
            item = await self._queue.get()
            if item is None:
                break
            yield item
