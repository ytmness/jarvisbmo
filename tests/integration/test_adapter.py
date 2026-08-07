from __future__ import annotations

from pathlib import Path

import pytest

from jarvis_core.adapter import SimulatedCursorAdapterClient


@pytest.mark.asyncio
async def test_simulated_adapter_happy_path() -> None:
    entry = Path("services/cursor-adapter/src/index.ts")
    # Prefer built JS if present; otherwise run via npx tsx without shell.
    tsx = Path("node_modules/tsx/dist/cli.mjs")
    if tsx.exists():
        client = SimulatedCursorAdapterClient(tsx, node_bin="node")
        # Specialized: pass adapter entry as extra via env is awkward; use node --import tsx
        # Simpler approach: spawn node with tsx registered.
    # Direct approach using node + tsx binary path script style:
    adapter_cli = Path("node_modules/tsx/dist/cli.mjs")
    if not adapter_cli.exists():
        pytest.skip("tsx not installed yet")

    import asyncio
    import json
    import os

    proc = await asyncio.create_subprocess_exec(
        "node",
        str(adapter_cli),
        str(entry),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env={**os.environ, "JARVIS_ADAPTER_MODE": "simulated"},
    )
    assert proc.stdin and proc.stdout
    proc.stdin.write(
        (json.dumps({"type": "start", "run_id": "run_test", "fixture": "happy_path"}) + "\n").encode()
    )
    await proc.stdin.drain()
    events = []
    while True:
        line = await proc.stdout.readline()
        if not line:
            break
        data = json.loads(line.decode())
        events.append(data["type"])
        if data["type"] in {"done", "error", "cancelled", "timeout"}:
            break
    proc.terminate()
    await proc.wait()
    assert "chunk" in events
    assert "tool_proposals" in events
    assert "done" in events
