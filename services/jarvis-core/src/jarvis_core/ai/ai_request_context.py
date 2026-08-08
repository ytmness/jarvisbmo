"""Selective assembly of context packs for an AI ask."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from jarvis_core.ai.intent_router import IntentCategory, IntentDecision


@dataclass
class AssembledContext:
    memory_pack: Any | None = None
    web_pack: Any | None = None
    graph_pack: Any | None = None
    visual_pack: Any | None = None
    persona_block: str | None = None
    capability_text: str | None = None
    session_block: str | None = None
    included: list[str] = field(default_factory=list)
    budgets: dict[str, int] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


def _pack_chars(pack: Any) -> int:
    if pack is None:
        return 0
    if isinstance(pack, str):
        return len(pack)
    if hasattr(pack, "model_dump_json"):
        try:
            return len(pack.model_dump_json())
        except Exception:
            pass
    try:
        import json

        return len(json.dumps(pack, default=str))
    except Exception:
        return len(str(pack))


def _truncate_text(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)] + "…"


class AiRequestContextBuilder:
    """Build only the packs needed for the current intent — never dump everything."""

    TOTAL_CHAR_BUDGET = 12_000

    def __init__(
        self,
        *,
        memory: Any | None = None,
        browser: Any | None = None,
        code_graph: Any | None = None,
        vision: Any | None = None,
        persona: Any | None = None,
        capability_text: str | None = None,
        capability_text_fn: Any | None = None,
        session_turns_fn: Any | None = None,
    ) -> None:
        self.memory = memory
        self.browser = browser
        self.code_graph = code_graph
        self.vision = vision
        self.persona = persona
        self.capability_text = capability_text
        self.capability_text_fn = capability_text_fn
        self.session_turns_fn = session_turns_fn

    async def build(
        self,
        *,
        prompt: str,
        decision: IntentDecision | None,
        session_id: str,
        project_id: str | None = None,
        profile_id: str = "conversation-fast",
    ) -> AssembledContext:
        out = AssembledContext()
        remaining = self.TOTAL_CHAR_BUDGET

        if self.persona is not None and hasattr(self.persona, "to_instructions_block"):
            block = self.persona.to_instructions_block()
            out.persona_block = _truncate_text(block, min(1500, remaining // 6))
            out.included.append("persona")
            out.budgets["persona"] = len(out.persona_block)
            remaining -= out.budgets["persona"]

        # Fresh capability text per request so backend mode flips are visible.
        cap_text = None
        if callable(self.capability_text_fn):
            try:
                cap_text = self.capability_text_fn(profile_id=profile_id)
            except TypeError:
                cap_text = self.capability_text_fn()
            except Exception as exc:
                out.notes.append(f"capabilities_unavailable:{type(exc).__name__}")
        if not cap_text:
            cap_text = self.capability_text
        if cap_text:
            out.capability_text = _truncate_text(cap_text, min(4000, remaining // 3))
            out.included.append("capabilities")
            out.budgets["capabilities"] = len(out.capability_text)
            remaining -= out.budgets["capabilities"]

        if callable(self.session_turns_fn):
            try:
                session_block = self.session_turns_fn(session_id) or ""
            except Exception as exc:
                session_block = ""
                out.notes.append(f"session_unavailable:{type(exc).__name__}")
            if session_block:
                out.session_block = _truncate_text(str(session_block), min(2000, remaining // 4))
                out.included.append("session")
                out.budgets["session"] = len(out.session_block)
                remaining -= out.budgets["session"]

        intent = decision.intent if decision else IntentCategory.CONVERSATION

        if intent in {IntentCategory.MEMORY, IntentCategory.CONVERSATION} and self.memory is not None:
            if intent == IntentCategory.MEMORY or len((prompt or "").split()) >= 4:
                try:
                    q = " ".join((prompt or "").split())[:200]
                    if len(q) >= 3:
                        searched = await self.memory.search(
                            {
                                "query": q,
                                "max_results": 5,
                                "max_snippet_chars": min(350, remaining // 4 or 200),
                                "session_id": session_id,
                            }
                        )
                        pack = searched.get("context_pack")
                        if pack:
                            out.memory_pack = pack
                            out.included.append("memory")
                            out.budgets["memory"] = min(3500, remaining // 3, _pack_chars(pack))
                            remaining -= out.budgets["memory"]
                except Exception as exc:
                    out.notes.append(f"memory_unavailable:{type(exc).__name__}")

        if intent == IntentCategory.DEVELOPER and self.code_graph is not None and project_id:
            try:
                from jarvis_graph_contracts.models import GraphOperation, GraphQuery

                out.graph_pack = await self.code_graph.build_context_pack(
                    GraphQuery(
                        project_id=project_id,
                        operation=GraphOperation.QUERY,
                        query=(prompt or "")[:500],
                        allow_stale=True,
                    )
                )
                out.included.append("graph")
                out.budgets["graph"] = min(4000, remaining // 3, _pack_chars(out.graph_pack))
                remaining -= out.budgets["graph"]
            except Exception as exc:
                out.notes.append(f"graph_unavailable:{type(exc).__name__}")

        if intent == IntentCategory.WEB and self.browser is not None:
            try:
                searched = await self.browser.search(
                    (prompt or "")[:200],
                    jarvis_session_id=session_id,
                    max_results=6,
                    freshness=True,
                )
                if searched.get("ok") and searched.get("context_pack"):
                    out.web_pack = searched["context_pack"]
                    out.included.append("web")
                    out.budgets["web"] = min(4000, remaining // 3, _pack_chars(out.web_pack))
                    remaining -= out.budgets["web"]
                else:
                    out.notes.append(f"web_failed:{searched.get('error') or 'unknown'}")
            except Exception as exc:
                out.notes.append(f"web_unavailable:{type(exc).__name__}")

        if intent == IntentCategory.VISION and self.vision is not None:
            try:
                # Local UIA/WGC inspect only — never force AI image release here.
                inspected = await self.vision.inspect_from_args(
                    {
                        "purpose": "conversation_context",
                        "release_to_ai": False,
                        "session_id": session_id,
                    }
                )
                pack = None
                if isinstance(inspected, dict):
                    pack = inspected.get("visual_context_pack") or inspected.get("context_pack")
                    if pack is None and inspected.get("ok") is not False:
                        from jarvis_vision_contracts.models import VisualContextPack

                        try:
                            pack = VisualContextPack.model_validate(inspected)
                        except Exception:
                            pack = inspected
                if pack is not None:
                    out.visual_pack = pack
                    out.included.append("vision")
                    out.budgets["vision"] = min(2000, remaining // 4, _pack_chars(pack))
                    remaining -= out.budgets["vision"]
                out.notes.append("vision_ai_release=false")
            except Exception as exc:
                out.notes.append(f"vision_unavailable:{type(exc).__name__}")

        used = sum(v for k, v in out.budgets.items() if k != "total_used")
        out.budgets["total_used"] = used
        out.budgets["total_budget"] = self.TOTAL_CHAR_BUDGET
        out.budgets["remaining"] = max(0, self.TOTAL_CHAR_BUDGET - used)
        if used > self.TOTAL_CHAR_BUDGET:
            # Soft truncate text blocks first if somehow over (defence in depth).
            overflow = used - self.TOTAL_CHAR_BUDGET
            for attr in ("capability_text", "session_block", "persona_block"):
                val = getattr(out, attr)
                if isinstance(val, str) and overflow > 0 and len(val) > 200:
                    cut = min(len(val) - 200, overflow)
                    setattr(out, attr, val[: len(val) - cut] + "…")
                    overflow -= cut
            out.notes.append("budget_enforced")
        return out
