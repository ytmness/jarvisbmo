"""Deterministic multi-step WindowsActionPlanner — not a general agent."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from jarvis_contracts.ids import new_id
from jarvis_windows_contracts.errors import WindowsErrorCode
from jarvis_windows_contracts.models import DesktopPlanLimits


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class PlanStep:
    tool_id: str
    arguments: dict[str, Any]
    speak: str | None = None


@dataclass
class WindowsActionPlan:
    plan_id: str
    application_id: str | None
    steps: list[PlanStep]
    created_at: datetime = field(default_factory=utc_now)
    status: str = "created"
    confirmation_binding: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "plan_id": self.plan_id,
            "application_id": self.application_id,
            "status": self.status,
            "steps": [
                {"tool_id": s.tool_id, "arguments": s.arguments, "speak": s.speak} for s in self.steps
            ],
            "created_at": self.created_at.isoformat(),
            "confirmation_binding": self.confirmation_binding,
        }


_CALC_OPEN = re.compile(
    r"\b(?:abre|abrir|lanza|inicia)\s+(?:la\s+)?calculadora\b",
    re.I,
)
_CALC_EXPR = re.compile(
    r"\b(?:calcula|pon|escribe|haz)\s+(?:en\s+(?:la\s+)?calculadora\s+)?"
    r"(\d{1,6})\s*(?:por|x|\*|veces)\s*(\d{1,6})\b",
    re.I,
)
_CALC_PLUS = re.compile(
    r"\b(?:calcula|pon|escribe|haz)\s+(?:en\s+(?:la\s+)?calculadora\s+)?"
    r"(\d{1,6})\s*(?:m[aá]s|\+|plus)\s*(\d{1,6})\b",
    re.I,
)
_CALC_EQUALS = re.compile(r"\b(?:pulsa|presiona|oprime)\s+(?:el\s+)?(?:igual|equals)\b", re.I)
_CALC_CLEAR = re.compile(
    r"\b(?:limpia|limpiar|borra|clear)\s+(?:la\s+)?calculadora\b|\blimpia\s+calculadora\b",
    re.I,
)
_NOTEPAD_WRITE = re.compile(
    r"\b(?:escribe|pon)\s+(?:este\s+texto\s+)?(?:en\s+(?:el\s+)?(?:bloc\s+de\s+notas|notepad)\s*)?[«\"'](.+?)[»\"']",
    re.I,
)


# Windows Calculator AutomationIds (standard Win11 Calculator)
_DIGIT_AID = {
    "0": "num0Button",
    "1": "num1Button",
    "2": "num2Button",
    "3": "num3Button",
    "4": "num4Button",
    "5": "num5Button",
    "6": "num6Button",
    "7": "num7Button",
    "8": "num8Button",
    "9": "num9Button",
}
_OP_AID = {
    "*": "multiplyButton",
    "x": "multiplyButton",
    "+": "plusButton",
    "-": "minusButton",
    "/": "divideButton",
}


class WindowsActionPlanner:
    def __init__(self, limits: DesktopPlanLimits | None = None) -> None:
        self.limits = limits or DesktopPlanLimits()
        self._plans: dict[str, WindowsActionPlan] = {}

    def try_plan(self, text: str) -> WindowsActionPlan | None:
        t = " ".join((text or "").strip().split())
        if not t:
            return None

        # "limpia calculadora" alone
        if _CALC_CLEAR.search(t) and not _CALC_EXPR.search(t) and not _CALC_PLUS.search(t):
            steps = [
                PlanStep("app.open", {"executable_id": "calculator"}, "Abro Calculator."),
                PlanStep(
                    "ui.invoke",
                    {
                        "executable_id": "calculator",
                        "control_id": "clear",
                        "selector": {"automation_id": "clearButton", "control_type": "Button"},
                    },
                    "Limpio.",
                ),
            ]
            return self._finalize("calculator", steps)

        m = _CALC_EXPR.search(t) or _CALC_PLUS.search(t)
        if m:
            a, b = m.group(1), m.group(2)
            op = "*" if _CALC_EXPR.search(t) else "+"
            steps: list[PlanStep] = []
            if _CALC_OPEN.search(t) or "calcula" in t.lower() or "calculadora" in t.lower():
                steps.append(PlanStep("app.open", {"executable_id": "calculator"}, "Abro Calculator."))
            steps.append(
                PlanStep(
                    "ui.invoke",
                    {
                        "executable_id": "calculator",
                        "control_id": "clear",
                        "selector": {"automation_id": "clearButton", "control_type": "Button"},
                    },
                )
            )
            steps.extend(self._digit_steps(a))
            steps.append(
                PlanStep(
                    "ui.invoke",
                    {
                        "executable_id": "calculator",
                        "control_id": "multiply" if op == "*" else "plus",
                        "selector": {
                            "automation_id": _OP_AID[op],
                            "control_type": "Button",
                        },
                    },
                )
            )
            steps.extend(self._digit_steps(b))
            steps.append(
                PlanStep(
                    "ui.invoke",
                    {
                        "executable_id": "calculator",
                        "control_id": "equals",
                        "selector": {"automation_id": "equalButton", "control_type": "Button"},
                    },
                    "Pulso igual.",
                )
            )
            return self._finalize("calculator", steps)

        if _CALC_EQUALS.search(t):
            steps = [
                PlanStep(
                    "ui.invoke",
                    {
                        "executable_id": "calculator",
                        "control_id": "equals",
                        "selector": {"automation_id": "equalButton", "control_type": "Button"},
                    },
                    "Pulso igual.",
                )
            ]
            return self._finalize("calculator", steps)

        m_note = _NOTEPAD_WRITE.search(t)
        if m_note:
            value = m_note.group(1)
            steps = [
                PlanStep("app.open", {"executable_id": "notepad"}, "Abro Notepad."),
                PlanStep(
                    "ui.set_value",
                    {
                        "executable_id": "notepad",
                        "control_id": "editor",
                        "selector": {"automation_id": "15", "control_type": "Document"},
                        "value": value[:4096],
                    },
                    "Escribo el texto.",
                ),
            ]
            return self._finalize("notepad", steps)

        return None

    def _digit_steps(self, number: str) -> list[PlanStep]:
        out: list[PlanStep] = []
        for ch in number:
            aid = _DIGIT_AID.get(ch)
            if not aid:
                continue
            out.append(
                PlanStep(
                    "ui.invoke",
                    {
                        "executable_id": "calculator",
                        "control_id": f"digit_{ch}",
                        "selector": {"automation_id": aid, "control_type": "Button"},
                    },
                )
            )
        return out

    def _finalize(self, app_id: str, steps: list[PlanStep]) -> WindowsActionPlan | None:
        if len(steps) > self.limits.max_desktop_steps:
            plan = WindowsActionPlan(
                plan_id=new_id("dplan"),
                application_id=app_id,
                steps=[],
                status="rejected",
            )
            plan.confirmation_binding = {
                "error_code": WindowsErrorCode.DESKTOP_PLAN_TOO_COMPLEX.value,
                "max_desktop_steps": self.limits.max_desktop_steps,
                "requested_steps": len(steps),
            }
            self._plans[plan.plan_id] = plan
            return plan
        plan = WindowsActionPlan(
            plan_id=new_id("dplan"),
            application_id=app_id,
            steps=steps,
            status="ready",
            confirmation_binding={
                "application_id": app_id,
                "allowed_controls": sorted(
                    {s.arguments.get("control_id") for s in steps if s.arguments.get("control_id")}
                ),
                "step_count": len(steps),
            },
        )
        self._plans[plan.plan_id] = plan
        return plan

    def get(self, plan_id: str) -> WindowsActionPlan | None:
        return self._plans.get(plan_id)

    async def execute(
        self,
        plan: WindowsActionPlan,
        *,
        session_id: str,
        submit_tool,
        resolve_window_id,
        risk_map: dict,
    ) -> dict[str, Any]:
        """Execute each step via submit_tool. resolve_window_id(app_id) -> window_id | None."""
        from jarvis_contracts.enums import RiskLevel

        if plan.status == "rejected":
            return {
                "error_code": WindowsErrorCode.DESKTOP_PLAN_TOO_COMPLEX.value,
                "plan": plan.to_dict(),
            }
        outcomes: list[dict[str, Any]] = []
        resolutions = 0
        window_ids: dict[str, str] = {}
        plan.status = "executing"
        for idx, step in enumerate(plan.steps):
            args = dict(step.arguments)
            # Resolve declarative ui.* args to runtime window_id
            if step.tool_id.startswith("ui."):
                app_id = args.pop("executable_id", plan.application_id)
                if app_id not in window_ids:
                    wid = await resolve_window_id(app_id)
                    resolutions += 1
                    if resolutions > self.limits.max_element_resolutions:
                        plan.status = "failed"
                        return {
                            "error_code": WindowsErrorCode.DESKTOP_PLAN_TOO_COMPLEX.value,
                            "outcomes": outcomes,
                            "plan": plan.to_dict(),
                        }
                    if not wid:
                        plan.status = "failed"
                        outcomes.append(
                            {
                                "index": idx,
                                "tool_id": step.tool_id,
                                "status": "failed",
                                "error_code": WindowsErrorCode.WINDOW_NOT_FOUND.value,
                            }
                        )
                        break
                    window_ids[app_id] = wid
                args["window_id"] = window_ids[app_id]
                # ensure selector is plain dict
                sel = args.get("selector")
                if hasattr(sel, "model_dump"):
                    args["selector"] = sel.model_dump(mode="json")

            risk = risk_map.get(step.tool_id) or RiskLevel.L1
            result = await submit_tool(
                session_id,
                tool_id=step.tool_id,
                arguments=args,
                expected_risk=risk,
            )
            status_val = getattr(getattr(result, "status", None), "value", str(getattr(result, "status", "")))
            payload = getattr(result, "result", None) or {}
            if not isinstance(payload, dict):
                payload = {}
            # Cache window_id from app.open
            if step.tool_id == "app.open" and payload.get("window_id"):
                exe = args.get("executable_id") or plan.application_id
                if exe:
                    window_ids[exe] = payload["window_id"]
            err = payload.get("error_code") or getattr(result, "error_code", None)
            if err == WindowsErrorCode.UNEXPECTED_DIALOG.value:
                plan.status = "stopped_dialog"
                outcomes.append(
                    {
                        "index": idx,
                        "tool_id": step.tool_id,
                        "status": "unexpected_dialog",
                        "error_code": err,
                    }
                )
                break
            if status_val not in {"completed", "partial"} or (
                err and err not in {WindowsErrorCode.ACTION_VERIFIED.value, None, "ok"}
                and err == WindowsErrorCode.ACTION_FAILED.value
            ):
                # ACTION_EXECUTED_UNVERIFIED still continues but is recorded
                if err == WindowsErrorCode.ACTION_EXECUTED_UNVERIFIED.value:
                    outcomes.append(
                        {
                            "index": idx,
                            "tool_id": step.tool_id,
                            "status": "unverified",
                            "error_code": err,
                            "payload_keys": list(payload.keys())[:12],
                        }
                    )
                    continue
                if status_val != "completed" and err not in {
                    WindowsErrorCode.ACTION_VERIFIED.value,
                    WindowsErrorCode.ACTION_EXECUTED_UNVERIFIED.value,
                }:
                    plan.status = "failed"
                    outcomes.append(
                        {
                            "index": idx,
                            "tool_id": step.tool_id,
                            "status": "failed",
                            "error_code": err or status_val,
                        }
                    )
                    break
            outcomes.append(
                {
                    "index": idx,
                    "tool_id": step.tool_id,
                    "status": "completed",
                    "verification": payload.get("verification"),
                    "action_result": payload.get("action_result"),
                    "window_id": payload.get("window_id"),
                }
            )
        else:
            plan.status = "completed"

        speak = "Listo."
        if plan.status == "stopped_dialog":
            speak = "Apareció un diálogo inesperado. Me detuve."
        elif plan.status == "failed":
            speak = "No pude completar la secuencia."
        elif any(o.get("status") == "unverified" for o in outcomes):
            speak = "Ejecuté la secuencia, pero no pude verificar todos los pasos."
        return {
            "plan": plan.to_dict(),
            "outcomes": outcomes,
            "speak_text": speak,
            "status": plan.status,
            "route": "desktop_plan",
        }
