from __future__ import annotations

import asyncio
import json
import os
from collections.abc import AsyncIterator, Callable, Awaitable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from jarvis_core.logging import redact


EventHandler = Callable[[dict[str, Any]], Awaitable[None] | None]


@dataclass
class CursorAdapterClient:
    """NDJSON v2 client over Node cursor-adapter (simulated or real)."""

    adapter_entry: Path
    mode: str = "simulated"
    node_bin: str = "node"
    tsx_cli: Path | None = None
    _proc: asyncio.subprocess.Process | None = None
    _reader_task: asyncio.Task | None = None
    _queues: dict[str, asyncio.Queue[dict[str, Any]]] = field(default_factory=dict)
    _broadcast: list[EventHandler] = field(default_factory=list)
    _ready: asyncio.Event = field(default_factory=asyncio.Event)
    last_status: dict[str, Any] = field(default_factory=dict)
    _models_queue: asyncio.Queue[dict[str, Any]] = field(default_factory=asyncio.Queue)

    def on_event(self, handler: EventHandler) -> None:
        self._broadcast.append(handler)

    async def request_models(self, *, refresh: bool = False) -> dict[str, Any]:
        await self.send({"type": "models.list", "refresh": refresh})
        return await asyncio.wait_for(self._models_queue.get(), timeout=30)

    async def start(self) -> None:
        if self._proc is not None:
            return
        tsx = self.tsx_cli or Path("node_modules/tsx/dist/cli.mjs")
        env = {**os.environ, "JARVIS_CURSOR_MODE": self.mode}
        # Never log env; strip accidental echo of secrets in child inherits only.
        self._proc = await asyncio.create_subprocess_exec(
            self.node_bin,
            str(tsx),
            str(self.adapter_entry),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
            cwd=str(self.adapter_entry.resolve().parents[3]),
        )
        self._reader_task = asyncio.create_task(self._read_loop())
        try:
            await asyncio.wait_for(self._ready.wait(), timeout=10)
        except TimeoutError as exc:
            raise RuntimeError("ADAPTER_START_TIMEOUT") from exc

    async def close(self) -> None:
        if self._proc is None:
            return
        try:
            await self.send({"type": "shutdown"})
        except Exception:
            pass
        if self._proc.stdin:
            self._proc.stdin.close()
        try:
            self._proc.terminate()
        except ProcessLookupError:
            pass
        await self._proc.wait()
        self._proc = None
        if self._reader_task:
            self._reader_task.cancel()

    async def send(self, command: dict[str, Any]) -> None:
        """Send NDJSON command; run.send may include optional images[]."""
        await self.start()
        assert self._proc and self._proc.stdin
        if self._proc.returncode is not None:
            self._proc = None
            self._ready = asyncio.Event()
            await self.start()
            assert self._proc and self._proc.stdin
        line = json.dumps(command, ensure_ascii=False) + "\n"
        try:
            self._proc.stdin.write(line.encode("utf-8"))
            await self._proc.stdin.drain()
        except (BrokenPipeError, ConnectionResetError, AttributeError):
            self._proc = None
            self._ready = asyncio.Event()
            await self.start()
            assert self._proc and self._proc.stdin
            self._proc.stdin.write(line.encode("utf-8"))
            await self._proc.stdin.drain()

    def subscribe_execution(self, execution_id: str) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._queues[execution_id] = q
        return q

    def unsubscribe_execution(self, execution_id: str) -> None:
        self._queues.pop(execution_id, None)

    async def events_for(self, execution_id: str) -> AsyncIterator[dict[str, Any]]:
        q = self._queues.get(execution_id) or self.subscribe_execution(execution_id)
        while True:
            item = await q.get()
            yield item
            if item.get("type") in {
                "response.completed",
                "run.cancelled",
                "run.failed",
                "run.timeout",
                "provider.unavailable",
            }:
                break

    async def _read_loop(self) -> None:
        assert self._proc and self._proc.stdout
        while True:
            raw = await self._proc.stdout.readline()
            if not raw:
                break
            try:
                data = json.loads(raw.decode("utf-8"))
            except json.JSONDecodeError:
                continue
            typ = data.get("type")
            payload = data.get("payload", {})
            if typ == "ready":
                self._ready.set()
            if typ == "status":
                self.last_status = payload
            if typ == "models":
                await self._models_queue.put(payload)
            exec_id = payload.get("execution_id")
            if exec_id and exec_id in self._queues:
                await self._queues[exec_id].put(data)
            for handler in list(self._broadcast):
                result = handler(data)
                if asyncio.iscoroutine(result):
                    await result
