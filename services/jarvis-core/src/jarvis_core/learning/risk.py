"""Skill risk aggregation — recomputed on every save and every execution."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from jarvis_contracts.enums import RiskLevel
from jarvis_core.learning.contracts import LearnedSkill, SkillRiskSummary, SkillStep

_ORDER = {RiskLevel.L0: 0, RiskLevel.L1: 1, RiskLevel.L2: 2, RiskLevel.L3: 3, RiskLevel.L4: 4}


class SkillRiskAggregator:
    def __init__(
        self,
        risk_map: Mapping[str, RiskLevel] | None = None,
        *,
        risk_resolver: Callable[[str, dict], RiskLevel | None] | None = None,
    ) -> None:
        self.risk_map = dict(risk_map or {})
        self.risk_resolver = risk_resolver

    def step_risk(self, step: SkillStep) -> RiskLevel:
        if self.risk_resolver is not None:
            resolved = self.risk_resolver(step.tool, step.args)
            if resolved is not None:
                return resolved
        return self.risk_map.get(step.tool, RiskLevel.L2)

    def summarize(self, skill: LearnedSkill | list[SkillStep]) -> SkillRiskSummary:
        steps = skill.steps if isinstance(skill, LearnedSkill) else skill
        per_step = [self.step_risk(s) for s in steps]
        if not per_step:
            return SkillRiskSummary(effective=RiskLevel.L0, per_step=[])
        effective = max(per_step, key=lambda r: _ORDER[r])
        return SkillRiskSummary(effective=effective, per_step=per_step)

    def attach(self, skill: LearnedSkill) -> LearnedSkill:
        summary = self.summarize(skill)
        return skill.model_copy(update={"risk_summary": summary})
