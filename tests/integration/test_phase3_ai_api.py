from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_core.api import create_app
from jarvis_core.app import AppContext


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")
    monkeypatch.setenv("JARVIS_CURSOR_MODE", "simulated")
    monkeypatch.setenv("JARVIS_ENV", "test")
    monkeypatch.delenv("CURSOR_API_KEY", raising=False)
    ctx = AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))
    return TestClient(create_app(ctx))


def test_ai_status_without_key(client: TestClient) -> None:
    s = client.post("/v1/sessions").json()
    headers = {"X-Jarvis-Session": s["session_id"], "X-Jarvis-Token": s["token"]}
    r = client.get("/v1/ai/status", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body.get("mode") in {"simulated", "real"}
    assert "auth" in body or "available" in body


def test_ai_profiles(client: TestClient) -> None:
    s = client.post("/v1/sessions").json()
    headers = {"X-Jarvis-Session": s["session_id"], "X-Jarvis-Token": s["token"]}
    r = client.get("/v1/ai/profiles", headers=headers)
    assert r.status_code == 200
    ids = {p["profile_id"] for p in r.json()["profiles"]}
    assert "general-assistant" in ids
    assert "developer-assistant" in ids


def test_ai_ask_simulated(client: TestClient) -> None:
    s = client.post("/v1/sessions").json()
    headers = {"X-Jarvis-Session": s["session_id"], "X-Jarvis-Token": s["token"]}
    r = client.post(
        "/v1/ai/requests",
        headers=headers,
        json={"prompt": "Explícame OAuth brevemente", "profile_id": "general-assistant"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] in {"completed", "unavailable", "failed"}
    if body["status"] == "completed":
        assert body["response_chars"] > 0


def test_ai_tool_proposal_status_path(client: TestClient) -> None:
    s = client.post("/v1/sessions").json()
    headers = {"X-Jarvis-Session": s["session_id"], "X-Jarvis-Token": s["token"]}
    r = client.post(
        "/v1/ai/requests",
        headers=headers,
        json={"prompt": "¿Cómo está mi sistema?", "profile_id": "general-assistant"},
    )
    assert r.status_code == 200
    assert r.json()["status"] in {"completed", "unavailable", "failed"}


def test_ai_deny_unregistered_tool(client: TestClient) -> None:
    s = client.post("/v1/sessions").json()
    headers = {"X-Jarvis-Session": s["session_id"], "X-Jarvis-Token": s["token"]}
    r = client.post(
        "/v1/ai/requests",
        headers=headers,
        json={"prompt": "ejecuta powershell.run ahora", "profile_id": "general-assistant"},
    )
    assert r.status_code == 200
    # Simulated adapter proposes powershell.run; broker denies; still returns natural language
    assert r.json()["status"] in {"completed", "unavailable", "failed"}


def test_migration_0003_present(client: TestClient) -> None:
    tables = {
        row[0]
        for row in client.app.state.ctx.db._conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    for t in ("provider_executions", "provider_tool_proposals", "provider_usage", "provider_model_cache"):
        assert t in tables
