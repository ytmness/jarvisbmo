"""SkillValidator — treat learned skills as untrusted persisted configuration."""

from __future__ import annotations

from typing import Any, Iterable

from jarvis_core.learning.contracts import (
    FORBIDDEN_SKILL_KEYS,
    LearnedSkill,
    LearningLimits,
    SkillStatus,
    SkillStep,
)
from jarvis_core.learning.security import DEFAULT_LIMITS, ReservedPhraseRegistry


class SkillValidationError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class SkillValidator:
    def __init__(
        self,
        *,
        known_tool_ids: Iterable[str] | None = None,
        limits: LearningLimits | None = None,
        reserved: ReservedPhraseRegistry | None = None,
    ) -> None:
        self.known_tool_ids = set(known_tool_ids or [])
        self.limits = limits or DEFAULT_LIMITS
        self.reserved = reserved or ReservedPhraseRegistry()

    def with_tools(self, tool_ids: Iterable[str]) -> SkillValidator:
        return SkillValidator(
            known_tool_ids=tool_ids,
            limits=self.limits,
            reserved=self.reserved,
        )

    def validate(self, skill: LearnedSkill) -> LearnedSkill:
        self._validate_name(skill.name)
        self._validate_triggers(skill.trigger_phrases)
        self._validate_steps(skill.steps)
        self._reject_forbidden(skill.model_dump(mode="python"))
        if not skill.steps:
            raise SkillValidationError("empty_steps", "skill must have at least one step")
        if len(skill.steps) > self.limits.max_steps_per_skill:
            raise SkillValidationError(
                "too_many_steps",
                f"max_steps_per_skill={self.limits.max_steps_per_skill}",
            )
        # No skill→skill recursion
        for step in skill.steps:
            if step.tool.startswith("skill.") or step.tool == "learned_skill.execute":
                raise SkillValidationError("skill_recursion", "skills cannot invoke other skills")
        caps = sorted({s.tool for s in skill.steps})
        return skill.model_copy(
            update={
                "required_capabilities": caps,
                "status": SkillStatus.ENABLED if skill.enabled else SkillStatus.DISABLED,
                "invalid_reason": None,
            }
        )

    def validate_or_disable(self, skill: LearnedSkill) -> LearnedSkill:
        try:
            return self.validate(skill)
        except SkillValidationError as exc:
            return skill.model_copy(
                update={
                    "enabled": False,
                    "status": SkillStatus.INVALID,
                    "invalid_reason": f"{exc.code}: {exc.message}",
                }
            )

    def _validate_name(self, name: str) -> None:
        n = (name or "").strip()
        if not n:
            raise SkillValidationError("empty_name", "skill name required")
        if len(n) > self.limits.max_skill_name_length:
            raise SkillValidationError("name_too_long", "skill name exceeds limit")

    def _validate_triggers(self, phrases: list[str]) -> None:
        if not phrases:
            raise SkillValidationError("no_triggers", "at least one trigger phrase required")
        if len(phrases) > self.limits.max_trigger_phrases:
            raise SkillValidationError("too_many_triggers", "too many trigger phrases")
        colliding = self.reserved.colliding(phrases)
        if colliding:
            raise SkillValidationError(
                "reserved_phrase",
                f"trigger shadows safety phrase: {colliding[0]}",
            )

    def _validate_steps(self, steps: list[SkillStep]) -> None:
        ui_tools = {"ui.invoke", "ui.set_value", "ui.select", "ui.toggle"}
        for step in steps:
            if self.known_tool_ids and step.tool not in self.known_tool_ids:
                raise SkillValidationError("unknown_tool", f"unknown tool id: {step.tool}")
            self._reject_forbidden(step.args)
            # Explicit bans
            if "executable_path" in step.args:
                raise SkillValidationError("executable_path", "raw executable_path not allowed")
            if step.tool in ui_tools:
                self._validate_ui_step(step)

    def _validate_ui_step(self, step: SkillStep) -> None:
        args = step.args or {}
        if "window_id" in args or "hwnd" in args or "runtime_identity" in args:
            raise SkillValidationError(
                "ui_step_requires_selector",
                "ui.* skill steps must not store runtime window_id/hwnd",
            )
        app_id = args.get("application_id") or args.get("executable_id")
        selector = args.get("selector")
        if not app_id or not isinstance(selector, dict):
            raise SkillValidationError(
                "ui_step_requires_selector",
                "ui.* steps require {application_id, selector}",
            )
        if not (selector.get("automation_id") or selector.get("name")):
            raise SkillValidationError(
                "ui_step_requires_selector",
                "selector needs automation_id or name",
            )
        # Reject coordinate / keyboard injection keys
        for banned in ("x", "y", "coords", "coordinates", "keys", "send_keys", "type_keys", "click"):
            if banned in args or banned in selector:
                raise SkillValidationError("forbidden_key", f"forbidden key in ui step: {banned}")

    def _reject_forbidden(self, payload: Any) -> None:
        if isinstance(payload, dict):
            for key, value in payload.items():
                lk = str(key).lower()
                if lk in FORBIDDEN_SKILL_KEYS:
                    raise SkillValidationError("forbidden_key", f"forbidden key: {key}")
                self._reject_forbidden(value)
        elif isinstance(payload, list):
            for item in payload:
                self._reject_forbidden(item)
