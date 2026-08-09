"""SkillCompiler — build LearnedSkill candidates from natural language / demonstration."""

from __future__ import annotations

import re
from typing import Any, Callable

from jarvis_contracts.ids import new_id
from jarvis_core.learning.contracts import (
    LearnedSkill,
    SkillProvenance,
    SkillStep,
)
from jarvis_core.learning.matcher import normalize_phrase


_DIRECT_RE = re.compile(
    r"cuando\s+diga\s+(?:[«\"'“](.+?)[»\"'”]|(.+?))\s*,\s*(.+)$",
    re.I,
)
_VOLUME_RE = re.compile(r"volumen(?:\s+al|\s+a|\s+en)?\s+(\d{1,3})", re.I)
_OPEN_RE = re.compile(r"(?:abre|abrir|lanza|inicia)\s+(?:la\s+|el\s+)?(.+)$", re.I)


class SkillCompiler:
    def __init__(
        self,
        *,
        resolve_app: Callable[[str], str | None] | None = None,
        route_action: Callable[[str], Any] | None = None,
    ) -> None:
        self.resolve_app = resolve_app
        self.route_action = route_action

    def compile_direct(
        self,
        text: str,
        *,
        created_via: str = "text",
        source_session: str | None = None,
    ) -> LearnedSkill | None:
        m = _DIRECT_RE.search(text)
        if not m:
            return None
        trigger = normalize_phrase(m.group(1) or m.group(2) or "")
        action = (m.group(3) or "").strip()
        if not trigger or not action:
            return None
        steps = self._steps_from_action(action)
        if not steps:
            return None
        skill_id = new_id("skill")
        return LearnedSkill(
            skill_id=skill_id,
            name=trigger,
            description=f"When user says '{trigger}'",
            trigger_phrases=[trigger],
            steps=steps,
            created_from="direct_instruction",
            provenance=SkillProvenance(
                created_via=created_via,  # type: ignore[arg-type]
                created_from="direct_instruction",
                source_session=source_session,
            ),
        )

    def compile_from_steps(
        self,
        name: str,
        steps: list[SkillStep],
        *,
        triggers: list[str] | None = None,
        created_via: str = "voice",
        created_from: str = "demonstration",
        source_session: str | None = None,
    ) -> LearnedSkill:
        n = normalize_phrase(name)
        return LearnedSkill(
            skill_id=new_id("skill"),
            name=n,
            description=f"Learned routine '{n}'",
            trigger_phrases=triggers or [n],
            steps=list(steps),
            created_from=created_from,
            provenance=SkillProvenance(
                created_via=created_via,  # type: ignore[arg-type]
                created_from=created_from,
                source_session=source_session,
            ),
        )

    def _steps_from_action(self, action: str) -> list[SkillStep]:
        if self.route_action is not None:
            decision = self.route_action(action)
            tool_id = getattr(decision, "tool_id", None) or (decision.get("tool_id") if isinstance(decision, dict) else None)
            args = getattr(decision, "arguments", None) or (decision.get("arguments") if isinstance(decision, dict) else {}) or {}
            if tool_id:
                return [SkillStep(tool=tool_id, args=dict(args))]

        vm = _VOLUME_RE.search(action)
        if vm:
            level = max(0, min(100, int(vm.group(1))))
            return [SkillStep(tool="audio.volume.set", args={"level": level})]

        om = _OPEN_RE.search(action)
        if om:
            raw = om.group(1).strip()
            app_id = None
            if self.resolve_app:
                app_id = self.resolve_app(raw)
            if app_id is None:
                # fallback: use normalized token
                app_id = normalize_phrase(raw).replace(" ", "_")
            return [SkillStep(tool="app.open", args={"executable_id": app_id})]
        return []
