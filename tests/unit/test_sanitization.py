from __future__ import annotations

from jarvis_core.logging import redact


def test_redacts_secret_keys() -> None:
    payload = {
        "token": "abc123",
        "nested": {"api_key": "xyz", "ok": True},
        "authorization": "Bearer hunter2",
    }
    out = redact(payload)
    assert out["token"] == "[REDACTED]"
    assert out["nested"]["api_key"] == "[REDACTED]"
    assert out["nested"]["ok"] is True
    assert out["authorization"] == "[REDACTED]"


def test_redacts_patterns_in_strings() -> None:
    out = redact({"msg": "use sk-abcdefghijklmnop please"})
    assert "[REDACTED]" in out["msg"]
