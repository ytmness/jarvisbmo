"""Backend-specific context projections for realtime vs deep reasoning."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from jarvis_ai_contracts.deep_reasoning import BoundedDeepContext
from jarvis_ai_contracts.persona_profile import PersonaProfile
from jarvis_ai_contracts.realtime import BoundedRealtimeContext
from jarvis_ai_contracts.task_routing import TaskRoute
from jarvis_core.ai.intent_router import IntentDecision


@dataclass
class ConversationContextBuilder:
    """Builds distinct bounded projections — never the same giant prompt for all backends."""

    capability_text_fn: Any | None = None
    capability_small_fn: Any | None = None
    ai_request_builder: Any | None = None  # optional AiRequestContextBuilder for deep packs

    def build_realtime(
        self,
        *,
        session_id: str,
        persona_profile: PersonaProfile,
        decision: IntentDecision | None,
        task_route: TaskRoute,
        recent_turns: list[tuple[str, str]] | None = None,
        referent_block: str = "",
        active_tasks: list[Any] | None = None,
    ) -> BoundedRealtimeContext:
        _ = decision
        turns = list(recent_turns or [])[-8:]
        caps = ""
        if callable(self.capability_small_fn):
            try:
                caps = self.capability_small_fn() or ""
            except Exception:
                caps = ""
        elif callable(self.capability_text_fn):
            try:
                # Truncate full catalog aggressively for realtime.
                full = self.capability_text_fn(profile_id="conversation-fast") or ""
                caps = full[:800] + ("…" if len(full) > 800 else "")
            except TypeError:
                try:
                    full = self.capability_text_fn() or ""
                    caps = full[:800]
                except Exception:
                    caps = ""
            except Exception:
                caps = ""

        active_task_summary = None
        running = [
            t
            for t in (active_tasks or [])
            if getattr(getattr(t, "status", None), "value", getattr(t, "status", None)) == "RUNNING"
            or str(getattr(t, "status", "")) == "RUNNING"
        ]
        if running:
            t0 = running[0]
            active_task_summary = f"{getattr(t0, 'task_id', '?')}:{getattr(t0, 'prompt_summary', '')[:80]}"

        included = [
            "identity",
            "soul",
            "user",
            "response_style",
            "recent_turns",
            "capabilities_small",
        ]
        if referent_block:
            included.append("referent")
        if active_task_summary:
            included.append("active_task")
        # Explicitly NOT including: graph, memory_full, source_tree, full_tool_catalog
        return BoundedRealtimeContext(
            session_id=session_id,
            identity_block=persona_profile.identity.to_block(minimal=False),
            soul_block=persona_profile.soul.to_block(),
            user_block=persona_profile.user.to_block(),
            response_style_block=persona_profile.response_style.to_block(),
            recent_turns=turns,
            active_referent_block=referent_block,
            active_plane=task_route.active_plane,
            active_task_summary=active_task_summary,
            capability_summary=caps,
            included=included,
        )

    def build_deep(
        self,
        *,
        session_id: str,
        persona_profile: PersonaProfile,
        decision: IntentDecision | None,
        task_route: TaskRoute,
        prompt: str,
        profile_id: str = "developer-assistant",
    ) -> BoundedDeepContext:
        required = set(task_route.required_context or [])
        included: list[str] = ["identity_min", "task"]
        notes: list[str] = []
        memory_present = "memory" in required
        graph_present = "graph" in required
        web_present = "web" in required
        visual_present = "visual" in required
        if memory_present:
            included.append("memory")
            notes.append("memory_pack_requested")
        if graph_present:
            included.append("graph")
            notes.append("graph_pack_requested")
        if web_present:
            included.append("web")
            notes.append("web_pack_requested")
        if visual_present:
            included.append("visual")
            notes.append("visual_pack_requested")

        caps = ""
        if callable(self.capability_text_fn):
            try:
                caps = self.capability_text_fn(profile_id=profile_id) or ""
            except TypeError:
                try:
                    caps = self.capability_text_fn() or ""
                except Exception:
                    caps = ""
            except Exception:
                caps = ""
        if caps:
            included.append("capabilities")

        # Do not put full packs into the bounded model — flags only (packs stay in Core ask path).
        _ = decision, prompt
        return BoundedDeepContext(
            session_id=session_id,
            identity_block=persona_profile.identity.to_block(minimal=True),
            task_prompt=prompt[:2000],
            response_style_hint=persona_profile.response_style.prompt_hint or "",
            memory_pack_present=memory_present,
            graph_pack_present=graph_present,
            web_pack_present=web_present,
            visual_pack_present=visual_present,
            capability_summary=caps[:2000],
            included=included,
            notes=notes,
        )
