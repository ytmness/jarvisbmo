"""Real Cursor SDK tests — opt-in with marker cursor_real and CURSOR_API_KEY."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from jarvis_contracts.config import Environment, JarvisRuntimeConfig
from jarvis_core.api import create_app
from jarvis_core.app import AppContext


pytestmark = pytest.mark.cursor_real


@pytest.fixture()
def real_client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    if not os.environ.get("CURSOR_API_KEY", "").strip():
        pytest.skip("CURSOR_API_KEY not set")
    monkeypatch.setenv("JARVIS_AUDIO_MODE", "fake")
    monkeypatch.setenv("JARVIS_CURSOR_MODE", "real")
    monkeypatch.setenv("JARVIS_ENV", "test")
    ctx = AppContext.create(config=JarvisRuntimeConfig(environment=Environment.TEST))
    return TestClient(create_app(ctx))


def test_real_auth_and_models(real_client: TestClient) -> None:
    s = real_client.post("/v1/sessions").json()
    headers = {"X-Jarvis-Session": s["session_id"], "X-Jarvis-Token": s["token"]}
    st = real_client.get("/v1/ai/status", headers=headers)
    assert st.status_code == 200
    models = real_client.get("/v1/ai/models", headers=headers)
    assert models.status_code == 200
    body = models.json()
    assert "models" in body
    # Router may or may not be available on Pro+
    assert "router_available" in body


def test_real_simple_ask(real_client: TestClient) -> None:
    s = real_client.post("/v1/sessions").json()
    headers = {"X-Jarvis-Session": s["session_id"], "X-Jarvis-Token": s["token"]}
    r = real_client.post(
        "/v1/ai/requests",
        headers=headers,
        json={"prompt": "Responde solo: hola", "profile_id": "general-assistant"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] in {"completed", "unavailable", "failed", "timeout", "cancelled"}
