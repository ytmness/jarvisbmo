from __future__ import annotations

import asyncio
import json
import os
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class AdapterEvent:
    type: str
    payload: dict[str, Any]


class SimulatedCursorAdapterClient:
    """Launch the TypeScript simulated adapter over NDJSON stdio (argv fixed, no shell)."""

    def __init__(self, adapter_entry: Path, *, node_bin: str = "node") -> None:
        self.adapter_entry = adapter_entry
        self.node_bin = node_bin
        self._proc: asyncio.subprocess.Process | None = None

    async def start(self) -> None:
        if self._proc is not None:
            return
        self._proc = await asyncio.create_subprocess_exec(
            self.node_bin,
            str(self.adapter_entry),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env={**os.environ, "JARVIS_ADAPTER_MODE": "simulated"},
        )

    async def close(self) -> None:
        if self._proc is None:
            return
        if self._proc.stdin:
            self._proc.stdin.close()
        try:
            self._proc.terminate()
        except ProcessLookupError:
            pass
        await self._proc.wait()
        self._proc = None

    async def run(self, command: dict[str, Any]) -> AsyncIterator[AdapterEvent]:
        await self.start()
        assert self._proc and self._proc.stdin and self._proc.stdout
        line = json.dumps(command, ensure_ascii=False) + "\n"
        self._proc.stdin.write(line.encode("utf-8"))
        await self._proc.stdin.drain()
        while True:
            raw = await self._proc.stdout.readline()
            if not raw:
                break
            data = json.loads(raw.decode("utf-8"))
            event = AdapterEvent(type=data["type"], payload=data.get("payload", {}))
            yield event
            if event.type in {"done", "error", "cancelled", "timeout"}:
                break

    async def cancel(self, run_id: str) -> None:
        await self.start()
        assert self._proc and self._proc.stdin
        cmd = {"type": "cancel", "run_id": run_id}
        self._proc.stdin.write((json.dumps(cmd) + "\n").encode("utf-8"))
        await self._proc.stdin.drain()
