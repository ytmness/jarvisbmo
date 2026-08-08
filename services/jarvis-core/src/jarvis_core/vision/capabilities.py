from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from jarvis_vision_contracts.models import ModelVisionCapability, ModelVisionStatus


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class ModelCapabilitiesConfig:
    overrides: list[dict[str, Any]]
    probe_version: str = "vision-probe-v1"
    sdk_version: str = "1.0.27"

    @classmethod
    def load(cls, path: Path | str | None = None) -> ModelCapabilitiesConfig:
        if path is None:
            return cls(overrides=[])
        p = Path(path)
        if not p.is_file():
            return cls(overrides=[])
        raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict):
            return cls(overrides=[])
        overrides = raw.get("overrides") or []
        if not isinstance(overrides, list):
            overrides = []
        return cls(
            overrides=[dict(x) for x in overrides if isinstance(x, dict)],
            probe_version=str(raw.get("probe_version", "vision-probe-v1")),
            sdk_version=str(raw.get("sdk_version", "1.0.27")),
        )


class ModelVisionCapabilityStore:
    """Cache per-model vision capability; ASSUMED overrides never gate release."""

    def __init__(
        self,
        *,
        config: ModelCapabilitiesConfig | None = None,
        cache_path: Path | str | None = None,
        provider: str = "cursor",
    ) -> None:
        self.config = config or ModelCapabilitiesConfig()
        self.provider = provider
        self.cache_path = Path(cache_path) if cache_path else Path("data/runtime/vision/capabilities.json")
        self._cache: dict[str, ModelVisionCapability] = {}
        self._load_cache()
        self._apply_assumed_overrides()

    def _cache_key(self, model_id: str) -> str:
        return "|".join(
            [
                self.provider,
                model_id,
                self.config.sdk_version,
                self.config.probe_version,
            ]
        )

    def _load_cache(self) -> None:
        if not self.cache_path.is_file():
            return
        try:
            raw = json.loads(self.cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(raw, dict):
            return
        for key, item in raw.items():
            if isinstance(item, dict):
                try:
                    self._cache[key] = ModelVisionCapability.model_validate(item)
                except Exception:
                    continue

    def save_cache(self) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {k: v.model_dump(mode="json") for k, v in self._cache.items()}
        self.cache_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _apply_assumed_overrides(self) -> None:
        for item in self.config.overrides:
            model_id = str(item.get("model_id") or "")
            if not model_id:
                continue
            status_raw = str(item.get("status") or ModelVisionStatus.ASSUMED.value)
            try:
                status = ModelVisionStatus(status_raw)
            except ValueError:
                status = ModelVisionStatus.ASSUMED
            if status != ModelVisionStatus.ASSUMED:
                continue
            cap = ModelVisionCapability(
                provider=self.provider,
                model_id=model_id,
                sdk_version=self.config.sdk_version,
                status=ModelVisionStatus.ASSUMED,
                evidence=str(item.get("evidence") or "yaml override"),
                verified_at=_now(),
                probe_version=self.config.probe_version,
            )
            self._cache[self._cache_key(model_id)] = cap

    def get(self, model_id: str) -> ModelVisionCapability:
        key = self._cache_key(model_id)
        if key in self._cache:
            return self._cache[key]
        return ModelVisionCapability(
            provider=self.provider,
            model_id=model_id,
            sdk_version=self.config.sdk_version,
            status=ModelVisionStatus.UNKNOWN,
            probe_version=self.config.probe_version,
        )

    def record_probe(self, capability: ModelVisionCapability) -> None:
        key = self._cache_key(capability.model_id)
        self._cache[key] = capability
        self.save_cache()

    def can_release_to_ai(self, model_id: str) -> bool:
        return self.get(model_id).status == ModelVisionStatus.VERIFIED_SUPPORTED

    def status_for_release(self, model_id: str) -> ModelVisionStatus:
        return self.get(model_id).status
