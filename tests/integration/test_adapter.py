from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest


@pytest.mark.asyncio
async def test_simulated_adapter_v2_happy_path() -> None:
    entry = Path("services/cursor-adapter/src/index.ts")
    adapter_cli = Path("node_modules/tsx/dist/cli.mjs")
    if not adapter_cli.exists():
        pytest.skip("tsx not installed yet")

    proc = await asyncio.create_subprocess_exec(
        "node",
        str(adapter_cli),
        str(entry),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env={**dict(**__import__("os").environ), "JARVIS_CURSOR_MODE": "simulated"},
    )
    assert proc.stdin and proc.stdout
    # wait ready
    ready = await asyncio.wait_for(proc.stdout.readline(), timeout=10)
    assert json.loads(ready.decode())["type"] == "ready"

    exec_id = "exe_test"
    proc.stdin.write(
        (
            json.dumps(
                {
                    "type": "agent.create",
                    "execution_id": exec_id,
                    "profile_id": "general-assistant",
                    "workspace": ".",
                    "model": {"id": "composer-2.5"},
                }
            )
            + "\n"
        ).encode()
    )
    await proc.stdin.drain()
    created = json.loads((await asyncio.wait_for(proc.stdout.readline(), timeout=5)).decode())
    assert created["type"] == "agent.created"

    proc.stdin.write(
        (json.dumps({"type": "run.send", "execution_id": exec_id, "prompt": "hola mundo"}) + "\n").encode()
    )
    await proc.stdin.drain()
    events = []
    while True:
        line = await asyncio.wait_for(proc.stdout.readline(), timeout=5)
        if not line:
            break
        data = json.loads(line.decode())
        events.append(data["type"])
        if data["type"] in {"response.completed", "run.failed", "run.cancelled", "run.timeout"}:
            break
    proc.terminate()
    await proc.wait()
    assert "run.started" in events
    assert "response.delta" in events
    assert "response.completed" in events
