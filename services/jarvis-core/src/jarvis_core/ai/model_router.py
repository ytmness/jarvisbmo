"""Simple intent/task-based model routing over ModelCatalog + TaskRoute."""

from __future__ import annotations

import os
from typing import Any

from jarvis_ai_contracts.models import ModelSelection, ModelSelectionMode, OptimizeFor
from jarvis_ai_contracts.task_routing import TaskComplexity, TaskRoute, TaskRouteKind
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

_DETERMINISTIC_ROUTES = frozenset(
    {"fast_path", "sleep", "stop", "learned_skill", "desktop_plan"}
)


class ModelRouter:
    """Clear rules — not a ML router. Emits TaskRoute then optional Cursor profile."""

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

    def route_task(
        self,
        decision: IntentDecision | None,
        *,
        referent_snapshot: dict[str, Any] | None = None,
        active_tasks: list[Any] | None = None,
        conversation_state: str | None = None,
    ) -> TaskRoute:
        """Map IntentDecision (+ optional ActiveReferent) to vendor-neutral TaskRoute."""
        _ = conversation_state  # reserved for follow-up-aware routing
        snap = referent_snapshot or {}
        active_plane = None
        if isinstance(snap.get("top"), dict):
            active_plane = snap["top"].get("plane") or snap["top"].get("plane_affinity")
        active_plane = active_plane or snap.get("active_plane") or snap.get("plane")

        if decision is None:
            return TaskRoute(
                route_kind=TaskRouteKind.REALTIME_CONVERSATION,
                complexity=TaskComplexity.FAST,
                reason="no_decision",
                required_context=["identity", "soul", "response_style", "recent_turns"],
                active_plane=str(active_plane) if active_plane else None,
                profile_hint="conversation-fast",
            )

        # Active referent continuity: desktop deixis stays deterministic.
        diag = getattr(decision, "referent_diagnostics", None) or {}
        if not isinstance(diag, dict):
            diag = {}
        reason_code = decision.reason_code or ""
        if (
            reason_code in {"active_referent_continuity", "pronoun_grounded", "AMBIGUOUS_ACTIVE_REFERENT"}
            and decision.route in _DETERMINISTIC_ROUTES
        ):
            return TaskRoute(
                route_kind=TaskRouteKind.DETERMINISTIC,
                complexity=TaskComplexity.LOCAL,
                reason=reason_code,
                required_context=["referent"],
                active_plane=str(
                    diag.get("plane_selected") or active_plane or "DESKTOP"
                ),
                profile_hint=None,
            )

        if decision.route in _DETERMINISTIC_ROUTES or decision.intent in {
            IntentCategory.SLEEP,
            IntentCategory.INTERRUPT,
            IntentCategory.LEARNED,
            IntentCategory.DESKTOP_PLAN,
        }:
            # SYSTEM status / greetings may be fast_path without tools.
            return TaskRoute(
                route_kind=TaskRouteKind.DETERMINISTIC,
                complexity=TaskComplexity.LOCAL,
                reason=reason_code or decision.route,
                required_context=["referent"] if diag else [],
                active_plane=str(diag.get("plane_selected") or active_plane)
                if (diag or active_plane)
                else None,
                profile_hint=None,
            )

        if decision.intent == IntentCategory.LOCAL_CONTROL and not decision.needs_ai:
            return TaskRoute(
                route_kind=TaskRouteKind.DETERMINISTIC,
                complexity=TaskComplexity.LOCAL,
                reason=reason_code or "local_control",
                required_context=[],
                active_plane=str(active_plane) if active_plane else None,
            )

        if decision.intent == IntentCategory.DEVELOPER or decision.style_class == "developer":
            return TaskRoute(
                route_kind=TaskRouteKind.DEEP_REASONING,
                complexity=TaskComplexity.DEEP,
                reason=reason_code or "developer",
                required_context=["identity_min", "task", "graph", "capabilities"],
                active_plane=str(diag.get("plane_selected") or active_plane or "DEVELOPER"),
                profile_hint="developer-assistant",
            )

        if decision.reason_code in {"complex_reasoning", "multi_step"} and decision.style_class in {
            "research",
            "developer",
        }:
            return TaskRoute(
                route_kind=TaskRouteKind.DEEP_REASONING,
                complexity=TaskComplexity.DEEP,
                reason=reason_code,
                required_context=["identity_min", "task", "capabilities"],
                active_plane=str(active_plane) if active_plane else None,
                profile_hint="complex-reasoning",
            )

        if decision.intent in {IntentCategory.WEB, IntentCategory.MEMORY, IntentCategory.VISION} and (
            decision.needs_ai or decision.route == "cursor"
        ):
            req = ["identity_min", "task", "capabilities"]
            if decision.intent == IntentCategory.WEB:
                req.append("web")
            if decision.intent == IntentCategory.MEMORY:
                req.append("memory")
            if decision.intent == IntentCategory.VISION:
                req.append("visual")
            return TaskRoute(
                route_kind=TaskRouteKind.DEEP_REASONING,
                complexity=TaskComplexity.NORMAL,
                reason=reason_code or decision.intent.value,
                required_context=req,
                active_plane=str(diag.get("plane_selected") or active_plane)
                if (diag or active_plane)
                else None,
                profile_hint=self.profile_for(decision),
            )

        # Conversational / greetings / ambiguous small-talk → realtime layer.
        if decision.intent == IntentCategory.CONVERSATION or (
            decision.needs_ai and decision.route == "cursor" and decision.style_class == "conversation"
        ):
            return TaskRoute(
                route_kind=TaskRouteKind.REALTIME_CONVERSATION,
                complexity=TaskComplexity.FAST,
                reason=reason_code or "conversation",
                required_context=[
                    "identity",
                    "soul",
                    "user",
                    "response_style",
                    "recent_turns",
                    "referent",
                    "capabilities_small",
                ],
                active_plane=str(active_plane) if active_plane else None,
                profile_hint="conversation-fast",
            )

        # Fallback: treat AI needs as realtime conversational unless developer signals.
        if decision.needs_ai or decision.route == "cursor":
            running = [t for t in (active_tasks or []) if getattr(t, "status", None) == "RUNNING"]
            _ = running
            return TaskRoute(
                route_kind=TaskRouteKind.REALTIME_CONVERSATION,
                complexity=TaskComplexity.FAST,
                reason=reason_code or "ai_fallback",
                required_context=["identity", "soul", "response_style", "recent_turns", "capabilities_small"],
                active_plane=str(active_plane) if active_plane else None,
                profile_hint=self.profile_for(decision),
            )

        return TaskRoute(
            route_kind=TaskRouteKind.DETERMINISTIC,
            complexity=TaskComplexity.LOCAL,
            reason=reason_code or "default_local",
            required_context=[],
            active_plane=str(active_plane) if active_plane else None,
        )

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
