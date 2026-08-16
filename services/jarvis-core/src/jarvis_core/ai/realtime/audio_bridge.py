"""PCM transport adapter for RealtimeConversationBackend — no devices, no broker."""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator, Iterable
from dataclasses import dataclass, field
from typing import Any, Protocol

from jarvis_ai_contracts.realtime import (
    BoundedRealtimeContext,
    RealtimeConversationEvent,
    RealtimeEventType,
)

DEFAULT_LIVE_AUDIO_TIMEOUT_S = 30.0


class PcmSink(Protocol):
    async def write(self, pcm: bytes, *, sample_rate_hz: int) -> None: ...

    async def stop(self) -> None: ...

    async def clear(self) -> None: ...


@dataclass
class InMemoryPcmSink:
    """Concatenates assistant PCM in RAM — never persisted, never SpeechPort/TTS."""

    chunks: list[tuple[bytes, int]] = field(default_factory=list)
    stopped: bool = False

    async def write(self, pcm: bytes, *, sample_rate_hz: int) -> None:
        if self.stopped or not pcm:
            return
        self.chunks.append((bytes(pcm), int(sample_rate_hz)))

    async def stop(self) -> None:
        self.stopped = True

    async def clear(self) -> None:
        self.chunks.clear()
        self.stopped = False

    @property
    def pcm(self) -> bytes:
        return b"".join(chunk for chunk, _rate in self.chunks)

    @property
    def sample_rate_hz(self) -> int:
        return self.chunks[0][1] if self.chunks else 0

    @property
    def byte_count(self) -> int:
        return len(self.pcm)


@dataclass
class RealtimeAudioBridge:
    """Feeds PCM into a RealtimeConversationBackend and writes assistant audio to a sink.

    Does not execute tools. TOOL_INTENT_PROPOSED events are collected for the caller.
    """

    backend: Any
    sink: PcmSink
    tool_intents: list[RealtimeConversationEvent] = field(default_factory=list)
    last_event_type: str | None = None
    chunks_in: int = 0
    chunks_out: int = 0
    _interrupted: bool = False
    _closed: bool = False

    async def interrupt(self) -> None:
        self._interrupted = True
        if hasattr(self.backend, "interrupt"):
            await self.backend.interrupt()
        await self.sink.stop()

    async def close(self) -> None:
        self._closed = True
        await self.sink.stop()
        if hasattr(self.backend, "close_session"):
            await self.backend.close_session()

    async def run_session(
        self,
        *,
        session_id: str,
        context: BoundedRealtimeContext,
        pcm_iter: AsyncIterator[tuple[bytes, int]] | Iterable[tuple[bytes, int]],
        timeout_s: float | None = None,
    ) -> dict[str, Any]:
        timeout = float(
            timeout_s
            if timeout_s is not None
            else os.environ.get("JARVIS_LIVE_AUDIO_TIMEOUT_S", DEFAULT_LIVE_AUDIO_TIMEOUT_S)
        )
        started = await self.backend.start_session(session_id=session_id, context=context)
        status = str(started.get("status") or "started")

        async def _pcm_stream() -> AsyncIterator[tuple[bytes, int]]:
            if hasattr(pcm_iter, "__aiter__"):
                async for item in pcm_iter:  # type: ignore[union-attr]
                    yield item
            else:
                for item in pcm_iter:  # type: ignore[union-attr]
                    yield item

        async def pump_in() -> None:
            async for chunk, rate in _pcm_stream():
                if self._interrupted or self._closed:
                    break
                await self.backend.send_audio_chunk(chunk, sample_rate_hz=int(rate))
                self.chunks_in += 1

        async def pump_out() -> None:
            async for ev in self.backend.receive_events():
                self.last_event_type = getattr(ev.type, "value", str(ev.type))
                if ev.type == RealtimeEventType.ASSISTANT_AUDIO_CHUNK:
                    pcm = ev.payload.get("pcm") or b""
                    if isinstance(pcm, str):
                        pcm = b""
                    rate = int(ev.payload.get("sample_rate_hz") or 0)
                    await self.sink.write(bytes(pcm), sample_rate_hz=rate)
                    self.chunks_out += 1
                elif ev.type == RealtimeEventType.TOOL_INTENT_PROPOSED:
                    self.tool_intents.append(ev)
                elif ev.type == RealtimeEventType.TURN_COMPLETE:
                    await self.sink.stop()
                    break
                elif ev.type in {
                    RealtimeEventType.INTERRUPTED,
                    RealtimeEventType.SESSION_ERROR,
                    RealtimeEventType.SESSION_CLOSED,
                }:
                    if ev.type == RealtimeEventType.SESSION_ERROR:
                        status_holder["status"] = "error"
                    await self.sink.stop()
                    if ev.type != RealtimeEventType.SESSION_CLOSED:
                        break

        status_holder = {"status": status}
        try:
            await asyncio.wait_for(asyncio.gather(pump_in(), pump_out()), timeout=timeout)
        except asyncio.TimeoutError:
            status_holder["status"] = "timeout"
            await self.interrupt()
            await self.close()
        except Exception:
            status_holder["status"] = "error"
            await self.sink.stop()
            await self.close()
            raise
        return {
            "status": status_holder["status"],
            "chunks_in": self.chunks_in,
            "chunks_out": self.chunks_out,
            "last_event": self.last_event_type,
            "tool_intent_count": len(self.tool_intents),
        }


@dataclass
class LiveAudioHarness:
    """Chunked diagnostic session (HTTP/CLI). Not the product voice path."""

    backend: Any
    sink: InMemoryPcmSink = field(default_factory=InMemoryPcmSink)
    bridge: RealtimeAudioBridge | None = None
    chunks_in: int = 0
    chunks_out: int = 0
    last_event_type: str | None = None
    _recv_task: asyncio.Task[Any] | None = None
    _closed: bool = False

    def __post_init__(self) -> None:
        self.bridge = RealtimeAudioBridge(backend=self.backend, sink=self.sink)

    async def start(self, *, session_id: str, context: BoundedRealtimeContext) -> dict[str, Any]:
        if hasattr(self.backend, "enable_audio"):
            self.backend.enable_audio = True
        result = await self.backend.start_session(session_id=session_id, context=context)
        self._recv_task = asyncio.create_task(self._recv_loop(), name=f"jarvis-live-audio-{session_id}")
        return result

    async def send_chunk(self, pcm: bytes, *, sample_rate_hz: int) -> None:
        if self._closed:
            return
        await self.backend.send_audio_chunk(pcm, sample_rate_hz=sample_rate_hz)
        self.chunks_in += 1

    async def interrupt(self) -> None:
        assert self.bridge is not None
        await self.bridge.interrupt()

    async def close(self) -> None:
        self._closed = True
        task = self._recv_task
        self._recv_task = None
        await self.sink.stop()
        if hasattr(self.backend, "close_session"):
            await self.backend.close_session()
        if task is not None:
            try:
                await asyncio.wait_for(task, timeout=2)
            except (asyncio.TimeoutError, asyncio.CancelledError, Exception):
                task.cancel()

    def status(self) -> dict[str, Any]:
        return {
            "chunks_in": self.chunks_in,
            "chunks_out": self.chunks_out,
            "last_event": self.last_event_type,
            "sink_stopped": self.sink.stopped,
            "sink_bytes": self.sink.byte_count,
            "sink_sample_rate_hz": self.sink.sample_rate_hz,
            "tool_intent_count": 0 if self.bridge is None else len(self.bridge.tool_intents),
            "backend_kind": getattr(self.backend, "kind", None),
        }

    async def _recv_loop(self) -> None:
        assert self.bridge is not None
        try:
            async for ev in self.backend.receive_events():
                self.last_event_type = getattr(ev.type, "value", str(ev.type))
                self.bridge.last_event_type = self.last_event_type
                if ev.type == RealtimeEventType.ASSISTANT_AUDIO_CHUNK:
                    pcm = ev.payload.get("pcm") or b""
                    if not isinstance(pcm, (bytes, bytearray)):
                        pcm = b""
                    rate = int(ev.payload.get("sample_rate_hz") or 0)
                    await self.sink.write(bytes(pcm), sample_rate_hz=rate)
                    self.chunks_out += 1
                    self.bridge.chunks_out = self.chunks_out
                elif ev.type == RealtimeEventType.TOOL_INTENT_PROPOSED:
                    self.bridge.tool_intents.append(ev)
                elif ev.type in {
                    RealtimeEventType.INTERRUPTED,
                    RealtimeEventType.SESSION_ERROR,
                    RealtimeEventType.SESSION_CLOSED,
                }:
                    await self.sink.stop()
                    if ev.type != RealtimeEventType.SESSION_CLOSED:
                        break
        except asyncio.CancelledError:
            return
        except Exception:
            await self.sink.stop()
