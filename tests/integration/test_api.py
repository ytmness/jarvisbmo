from __future__ import annotations

from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from jarvis_core.api import assert_loopback_host, create_app
from jarvis_core.app import AppContext
from jarvis_core.logging import configure_logging, redact
from jarvis_core.persistence import AuditSink, Database
from jarvis_events.bus import InMemoryEventBus
from jarvis_policy.engine import PolicyEngine
from jarvis_tool_sdk.diagnostics import build_diagnostic_registry


def _fake_audio(tmp_path: Path) -> dict:
    from jarvis_audio.fakes import (
        EnergyVad,
        FakeCapture,
        FakeDeviceEnumerator,
        FakeModelManager,
        FakeSpeech,
        FakeTranscriber,
    )

    return {
        "devices": FakeDeviceEnumerator(),
        "capture": FakeCapture(),
        "vad": EnergyVad(),
        "transcriber": FakeTranscriber(),
        "speech": FakeSpeech(),
        "models": FakeModelManager(root=tmp_path / "data" / "models" / "whisper"),
        "mode": "fake",
    }


def _ctx(tmp_path: Path) -> AppContext:
    (tmp_path / "data" / "database").mkdir(parents=True)
    (tmp_path / "data" / "logs").mkdir(parents=True)
    db = Database(tmp_path / "data" / "database" / "api.sqlite3")
    db.migrate()
    bus = InMemoryEventBus()
    ctx = AppContext(
        root=tmp_path,
        db=db,
        bus=bus,
        policy=PolicyEngine(),
        registry=build_diagnostic_registry(),
        audit=AuditSink(db, redact),
        logger=configure_logging(tmp_path / "data" / "logs"),
        audio_services=_fake_audio(tmp_path),
    )
    bus.subscribe(None, lambda e: db.record_audit_event(e, redact(e.payload)))
    return ctx


@pytest.mark.asyncio
async def test_api_health_and_tool(tmp_path: Path) -> None:
    app = create_app(_ctx(tmp_path))
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        health = await client.get("/v1/health")
        assert health.status_code == 200
        assert health.json()["bind"] == "127.0.0.1"
        session = (await client.post("/v1/sessions")).json()
        headers = {
            "X-Jarvis-Session": session["session_id"],
            "X-Jarvis-Token": session["token"],
        }
        result = await client.post(
            "/v1/requests",
            headers=headers,
            json={
                "tool_id": "system.get_status",
                "expected_risk": "L0",
                "arguments": {},
            },
        )
        assert result.status_code == 200
        body = result.json()
        assert body["status"] == "completed"


def test_assert_loopback_host() -> None:
    assert_loopback_host("127.0.0.1")
    with pytest.raises(RuntimeError):
        assert_loopback_host("0.0.0.0")
