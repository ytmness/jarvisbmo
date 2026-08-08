"""Simple intent/task-based model routing over ModelCatalog."""

from __future__ import annotations

import os
from typing import Any

from jarvis_ai_contracts.models import ModelSelection, ModelSelectionMode, OptimizeFor
from jarvis_core.ai.intent_router import IntentCategory, IntentDecision
from jarvis_core.ai.profiles import get_profile

# Env overrides preferred model IDs — never hardcode a single eternal truth.
_ENV_KEYS = {
    "conversation-fast": "JARVIS_CONVERSATION_MODEL",
    "developer-assistant": "JARVIS_DEVELOPER_PLANNER_MODEL",
    "developer-planner": "JARVIS_DEVELOPER_PLANNER_MODEL",
    "developer-implementer": "JARVIS_DEVELOPER_IMPLEMENTER_MODEL",
    "developer-reviewer": "JARVIS_DEVELOPER_REVIEWER_MODEL",
    "visual-observer": "JARVIS_VISION_MODEL",
    "complex-reasoning": "JARVIS_COMPLEX_REASONING_MODEL",
    "web-researcher": "JARVIS_WEB_MODEL",
}


class ModelRouter:
    """Clear rules — not a ML router."""

    def __init__(self, catalog: Any, *, vision_verified: bool = False) -> None:
        self.catalog = catalog
        self.vision_verified = vision_verified or (
            os.environ.get("JARVIS_VISION_MODEL_VERIFIED", "").strip().lower() in {"1", "true", "yes"}
        )

    def profile_for(self, decision: IntentDecision | None) -> str:
        if decision is None:
            return "conversation-fast"
        if decision.route == "fast_path":
            return "conversation-fast"  # unused when no model
        # Complex reasoning: long / multi-clause conversational or explicit reason_code.
        if decision.reason_code in {"complex_reasoning", "multi_step"} or (
            decision.intent == IntentCategory.CONVERSATION
            and decision.ambiguity
            and decision.confidence < 0.35
        ):
            # Only escalate when the user text looks long/complex via style_class research/developer.
            if decision.style_class in {"research", "developer"}:
                return "complex-reasoning"
        mapping = {
            IntentCategory.CONVERSATION: "conversation-fast",
            IntentCategory.LOCAL_CONTROL: "conversation-fast",
            IntentCategory.MEMORY: "conversation-fast",
            IntentCategory.WEB: "web-researcher",
            IntentCategory.VISION: "visual-observer",
            IntentCategory.DEVELOPER: "developer-assistant",
            IntentCategory.SYSTEM: "conversation-fast",
            IntentCategory.SLEEP: "conversation-fast",
            IntentCategory.INTERRUPT: "conversation-fast",
            IntentCategory.UNKNOWN: "conversation-fast",
        }
        return mapping.get(decision.intent, "conversation-fast")

    def resolve(
        self,
        decision: IntentDecision | None,
        *,
        profile_override: str | None = None,
        model_override: ModelSelection | None = None,
    ) -> tuple[str, dict[str, Any]]:
        profile_id = profile_override or self.profile_for(decision)
        # Vision gate: never claim a verified visual model unless env/flag says so.
        vision_gate = None
        if decision and decision.intent == IntentCategory.VISION and not self.vision_verified:
            vision_gate = "MODEL_CAPABILITY_UNKNOWN"
        profile = get_profile(profile_id)
        selection = model_override or profile.model_policy
        env_key = _ENV_KEYS.get(profile_id)
        if env_key and os.environ.get(env_key):
            selection = ModelSelection(
                mode=ModelSelectionMode.AUTO,
                model_id=os.environ[env_key].strip(),
                optimize_for=selection.optimize_for,
            )
        if decision and decision.intent == IntentCategory.CONVERSATION and model_override is None and not env_key:
            selection = ModelSelection(
                mode=ModelSelectionMode.AUTO,
                model_id=selection.model_id or profile.model_policy.model_id,
                optimize_for=OptimizeFor.SPEED,
            )
        resolved = self.catalog.resolve(selection)
        payload = resolved.to_sdk_payload() if hasattr(resolved, "to_sdk_payload") else {}
        if vision_gate:
            payload = dict(payload)
            payload["vision_capability"] = vision_gate
        return profile_id, payload
