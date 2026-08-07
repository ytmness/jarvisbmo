from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_core.api import create_app
from jarvis_core.app import AppContext
from jarvis_core.persistence.audit_policy import AUDIT_EVENT_ALLOWLIST, should_persist
from jarvis_contracts.models import EventEnvelope


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")
    monkeypatch.setenv("JARVIS_ENV", "test")
    # Redirect data dir by creating app under tmp - AppContext uses repo root.
    # Ensure DB is writable under repo data; migrate 0002 applied.
    ctx = AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))
    assert ctx.audio_services["mode"] == "fake"
    return TestClient(create_app(ctx))


def test_audio_devices_endpoint(client: TestClient) -> None:
    s = client.post("/v1/sessions").json()
    headers = {"X-Jarvis-Session": s["session_id"], "X-Jarvis-Token": s["token"]}
    r = client.get("/v1/audio/devices", headers=headers)
    assert r.status_code == 200
    assert len(r.json()["devices"]) >= 1


def test_models_list_no_download(client: TestClient) -> None:
    s = client.post("/v1/sessions").json()
    headers = {"X-Jarvis-Session": s["session_id"], "X-Jarvis-Token": s["token"]}
    r = client.get("/v1/audio/models", headers=headers)
    assert r.status_code == 200
    assert "models" in r.json()


def test_audit_allowlist_blocks_transcript_events() -> None:
    ev = EventEnvelope(
        event_type="audio.raw_transcript",
        session_id="ses_x",
        source="core",
        payload={"text": "secret transcript"},
    )
    assert should_persist(ev) is False
    assert "audio.transcription.completed" in AUDIT_EVENT_ALLOWLIST


def test_migration_0002_tables_exist(client: TestClient) -> None:
    # opening app migrates; query sqlite tables via context
    ctx = client.app.state.ctx
    tables = {
        row[0]
        for row in ctx.db._conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    for t in ("audio_config", "audio_devices_selected", "audio_models", "audio_benchmarks", "audio_metrics"):
        assert t in tables
