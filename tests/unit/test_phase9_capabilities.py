from __future__ import annotations

from datetime import datetime, timezone

from jarvis_vision_contracts.models import ModelVisionCapability, ModelVisionStatus
from jarvis_core.vision.capabilities import ModelCapabilitiesConfig, ModelVisionCapabilityStore


def test_unknown_blocks_ai_release() -> None:
    store = ModelVisionCapabilityStore(config=ModelCapabilitiesConfig(overrides=[]))
    assert store.status_for_release("unknown-model") == ModelVisionStatus.UNKNOWN
    assert store.can_release_to_ai("unknown-model") is False


def test_assumed_does_not_equal_verified_supported() -> None:
    store = ModelVisionCapabilityStore(
        config=ModelCapabilitiesConfig(
            overrides=[
                {
                    "model_id": "composer-2.5",
                    "status": "ASSUMED",
                    "evidence": "yaml override for tests",
                }
            ]
        )
    )
    cap = store.get("composer-2.5")
    assert cap.status == ModelVisionStatus.ASSUMED
    assert cap.status != ModelVisionStatus.VERIFIED_SUPPORTED
    assert store.can_release_to_ai("composer-2.5") is False


def test_verified_supported_allows_release() -> None:
    store = ModelVisionCapabilityStore(config=ModelCapabilitiesConfig(overrides=[]))
    store.record_probe(
        ModelVisionCapability(
            provider="cursor",
            model_id="probe-model",
            sdk_version="1.0.27",
            status=ModelVisionStatus.VERIFIED_SUPPORTED,
            evidence="4-digit challenge passed",
            verified_at=datetime.now(timezone.utc),
        )
    )
    assert store.can_release_to_ai("probe-model") is True
    assert store.status_for_release("probe-model") == ModelVisionStatus.VERIFIED_SUPPORTED
