from __future__ import annotations

import os
from enum import StrEnum

from pydantic import BaseModel, Field


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class ConversationBackendKind(StrEnum):
    """Mirrors jarvis_ai_contracts.realtime.ConversationBackendKind for runtime config."""

    CURRENT = "current"
    FAKE_REALTIME = "fake_realtime"
    GEMINI_LIVE = "gemini_live"


class ConfirmationTtlConfig(BaseModel):
    voice_confirmation_ttl_seconds: int = Field(default=30, ge=5, le=300)
    visual_confirmation_ttl_seconds: int = Field(default=60, ge=5, le=600)


class JarvisRuntimeConfig(BaseModel):
    environment: Environment = Environment.DEVELOPMENT
    confirmation_ttl: ConfirmationTtlConfig = Field(default_factory=ConfirmationTtlConfig)
    enable_diagnostic_tools: bool | None = None
    conversation_backend: ConversationBackendKind = ConversationBackendKind.CURRENT

    @property
    def diagnostics_enabled(self) -> bool:
        if self.enable_diagnostic_tools is not None:
            return self.enable_diagnostic_tools
        return self.environment in {Environment.DEVELOPMENT, Environment.TEST}


def load_runtime_config() -> JarvisRuntimeConfig:
    raw = os.environ.get("JARVIS_ENV", Environment.DEVELOPMENT.value).strip().lower()
    try:
        env = Environment(raw)
    except ValueError:
        env = Environment.DEVELOPMENT
    backend_raw = os.environ.get("JARVIS_CONVERSATION_BACKEND", ConversationBackendKind.CURRENT.value)
    backend_raw = (backend_raw or ConversationBackendKind.CURRENT.value).strip().lower()
    try:
        backend = ConversationBackendKind(backend_raw)
    except ValueError:
        backend = ConversationBackendKind.CURRENT
    return JarvisRuntimeConfig(environment=env, conversation_backend=backend)
