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
    result_value: str | None = None
    expression: str | None = None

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
            "result_value": self.result_value,
            "expression": self.expression,
        }


_CALC_OPEN = re.compile(
    r"\b(?:abre|abrir|lanza|inicia)\s+(?:la\s+)?calculadora\b",
    re.I,
)
# "calcula/multiplica/suma 25 por 4" and bare "25 por 4" / "25 x 30"
_CALC_MUL = re.compile(
    r"(?:(?:calcula|calcular|multiplica(?:r)?|haz|pon|escribe|multiplicaci[oó]n(?:\s+de)?)\s+)?"
    r"(?:en\s+(?:la\s+)?calculadora\s+)?"
    r"(\d{1,8})\s*(?:por|x|\*|veces)\s*(\d{1,8})\b",
    re.I,
)
_CALC_ADD = re.compile(
    r"(?:(?:calcula|calcular|suma(?:r)?|haz|pon|escribe)\s+)?"
    r"(?:en\s+(?:la\s+)?calculadora\s+)?"
    r"(\d{1,8})\s*(?:m[aá]s|\+|plus)\s*(\d{1,8})\b",
    re.I,
)
_CALC_SUB = re.compile(
    r"(?:(?:calcula|calcular|resta(?:r)?|haz|pon|escribe)\s+)?"
    r"(?:en\s+(?:la\s+)?calculadora\s+)?"
    r"(\d{1,8})\s*(?:menos|\-|minus)\s*(\d{1,8})\b",
    re.I,
)
_CALC_DIV = re.compile(
    r"(?:(?:calcula|calcular|divide(?:r)?|divisi[oó]n(?:\s+de)?|haz|pon|escribe)\s+)?"
    r"(?:en\s+(?:la\s+)?calculadora\s+)?"
    r"(\d{1,8})\s*(?:entre|dividido\s+(?:entre|por)|/|÷)\s*(\d{1,8})\b",
    re.I,
)
_CALC_EQUALS = re.compile(r"\b(?:pulsa|presiona|oprime)\s+(?:el\s+)?(?:igual|equals)\b", re.I)
_CALC_CLEAR = re.compile(
    r"\b(?:limpia|limpiar|borra|clear)\s+(?:la\s+)?calculadora\b|\blimpia\s+calculadora\b",
    re.I,
)
_NOTEPAD_WRITE_QUOTED = re.compile(
    r"\b(?:escribe|pon)\s+(?:este\s+texto\s+)?(?:en\s+(?:el\s+)?(?:bloc\s+de\s+notas|notepad)\s*)?[«\"'](.+?)[»\"']",
    re.I,
)
# Natural speech: "escribe hola en el bloc de notas"
_NOTEPAD_WRITE_NATURAL = re.compile(
    r"\b(?:escribe|pon|escrib[ei])\s+"
    r"(.+?)\s+"
    r"en\s+(?:el\s+)?(?:bloc(?:\s+de\s+notas)?|notepad)\b",
    re.I,
)
# "escribe en el bloc de notas hola" / "escribe en notepad: hola"
_NOTEPAD_WRITE_AFTER = re.compile(
    r"\b(?:escribe|pon)\s+en\s+(?:el\s+)?(?:bloc(?:\s+de\s+notas)?|notepad)\s*[:\-]?\s+(.+)$",
    re.I,
)
# "en el bloc de notas escribe hola"
_NOTEPAD_WRITE_PREFIX = re.compile(
    r"\ben\s+(?:el\s+)?(?:bloc(?:\s+de\s+notas)?|notepad)\s+"
    r"(?:escribe|pon)\s+(.+)$",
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
        if _CALC_CLEAR.search(t) and not any(
            rx.search(t) for rx in (_CALC_MUL, _CALC_ADD, _CALC_SUB, _CALC_DIV)
        ):
            steps = [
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
            # Ensure a window exists without forcing a second instance when already open.
            steps.insert(0, PlanStep("app.open", {"executable_id": "calculator"}, "Abro Calculator."))
            return self._finalize("calculator", steps)

        op: str | None = None
        a = b = None
        m = _CALC_MUL.search(t)
        if m:
            a, b, op = m.group(1), m.group(2), "*"
        else:
            m = _CALC_ADD.search(t)
            if m:
                a, b, op = m.group(1), m.group(2), "+"
            else:
                m = _CALC_SUB.search(t)
                if m:
                    a, b, op = m.group(1), m.group(2), "-"
                else:
                    m = _CALC_DIV.search(t)
                    if m:
                        a, b, op = m.group(1), m.group(2), "/"

        if op and a is not None and b is not None:
            control_op = {"*": "multiply", "+": "plus", "-": "minus", "/": "divide"}[op]
            result_value: str | None = None
            expression = f"{a} {op} {b}"
            try:
                ai_n, bi_n = int(a), int(b)
                if op == "*":
                    result_value = str(ai_n * bi_n)
                elif op == "+":
                    result_value = str(ai_n + bi_n)
                elif op == "-":
                    result_value = str(ai_n - bi_n)
                elif op == "/" and bi_n != 0:
                    q, r = divmod(ai_n, bi_n)
                    result_value = str(q) if r == 0 else f"{ai_n / bi_n:.6g}"
            except Exception:
                result_value = None
            speak_done = f"El resultado es {result_value}." if result_value else "Listo."
            steps = [
                # Skipped at runtime if Calculator is already open.
                PlanStep("app.open", {"executable_id": "calculator"}, "Uso Calculator."),
                PlanStep(
                    "ui.invoke",
                    {
                        "executable_id": "calculator",
                        "control_id": "clear",
                        "selector": {"automation_id": "clearButton", "control_type": "Button"},
                    },
                ),
            ]
            steps.extend(self._digit_steps(a))
            steps.append(
                PlanStep(
                    "ui.invoke",
                    {
                        "executable_id": "calculator",
                        "control_id": control_op,
                        "selector": {"automation_id": _OP_AID[op], "control_type": "Button"},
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
                    speak_done,
                )
            )
            plan = self._finalize("calculator", steps)
            if plan is not None:
                plan.result_value = result_value
                plan.expression = expression
            return plan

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

        value = self._extract_notepad_text(t)
        if value:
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

    @staticmethod
    def _extract_notepad_text(text: str) -> str | None:
        """Parse write-to-notepad intents from quoted or natural Spanish."""
        for rx in (
            _NOTEPAD_WRITE_QUOTED,
            _NOTEPAD_WRITE_NATURAL,
            _NOTEPAD_WRITE_AFTER,
            _NOTEPAD_WRITE_PREFIX,
        ):
            m = rx.search(text)
            if not m:
                continue
            value = " ".join((m.group(1) or "").strip().split())
            # Drop trailing filler STT often appends
            value = re.sub(
                r"\s+(?:por\s+favor|please|ahora|ahorita|ya)\s*$",
                "",
                value,
                flags=re.I,
            ).strip(" .,;:¡!¿?")
            if len(value) < 1:
                continue
            # Reject if we accidentally captured the target phrase itself
            low = value.lower()
            if low in {"el bloc de notas", "bloc de notas", "notepad", "el notepad"}:
                continue
            return value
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

        async def _find_or_open(app_id: str | None, *, open_if_missing: bool) -> str | None:
            if not app_id:
                return None
            # Prefer already cached id for this plan run
            if app_id in window_ids:
                return window_ids[app_id]
            # Callbacks may accept open_if_missing kw; fall back gracefully.
            try:
                wid = await resolve_window_id(app_id, open_if_missing=open_if_missing)
            except TypeError:
                wid = await resolve_window_id(app_id)
            return wid

        for idx, step in enumerate(plan.steps):
            args = dict(step.arguments)
            # Skip duplicate app.open when the target app is already visible
            if step.tool_id == "app.open":
                exe = args.get("executable_id") or plan.application_id
                existing = await _find_or_open(exe, open_if_missing=False)
                resolutions += 1
                if existing:
                    window_ids[exe] = existing
                    outcomes.append(
                        {
                            "index": idx,
                            "tool_id": step.tool_id,
                            "status": "skipped_already_open",
                            "window_id": existing,
                        }
                    )
                    continue

            # Resolve declarative ui.* args to runtime window_id
            if step.tool_id.startswith("ui."):
                app_id = args.pop("executable_id", plan.application_id)
                if app_id not in window_ids:
                    wid = await _find_or_open(app_id, open_if_missing=True)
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
                if app_id:
                    args["executable_id"] = app_id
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
            if status_val == "confirmation_required":
                plan.status = "awaiting_confirmation"
                challenge = getattr(result, "challenge", None) or "confirmar"
                outcomes.append(
                    {
                        "index": idx,
                        "tool_id": step.tool_id,
                        "status": "confirmation_required",
                        "challenge": challenge,
                    }
                )
                return {
                    "plan": plan.to_dict(),
                    "outcomes": outcomes,
                    "speak_text": f"Necesito confirmación. Di {challenge}.",
                    "status": "confirmation_required",
                    "route": "desktop_plan",
                    "challenge": challenge,
                }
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
            hard_fail_codes = {
                WindowsErrorCode.UIA_ELEMENT_NOT_FOUND.value,
                WindowsErrorCode.UIA_ELEMENT_AMBIGUOUS.value,
                WindowsErrorCode.UIA_UNAVAILABLE.value,
                WindowsErrorCode.UI_ELEMENT_STALE.value,
                WindowsErrorCode.WINDOW_NOT_FOUND.value,
                WindowsErrorCode.ACTION_FAILED.value,
                "INTERNAL_ERROR",
                "POLICY_DENIED",
                "manifest_missing",
            }
            if err in hard_fail_codes or status_val not in {"completed", "partial"}:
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
            last_err = None
            for o in reversed(outcomes):
                if o.get("error_code"):
                    last_err = o.get("error_code")
                    break
            if last_err == WindowsErrorCode.UIA_ELEMENT_NOT_FOUND.value:
                if plan.application_id == "notepad":
                    speak = "No encontré el editor del bloc de notas. ¿Está abierto en primer plano?"
                else:
                    speak = "No encontré el botón en Calculator. ¿Está en modo Estándar?"
            elif last_err in {
                WindowsErrorCode.UIA_PATTERN_UNSUPPORTED.value,
                "UIA_PATTERN_UNSUPPORTED",
            }:
                speak = "Ese control no admite escritura por accesibilidad."
            else:
                speak = "No pude completar la secuencia."
        elif plan.status == "completed" and plan.result_value:
            speak = f"El resultado es {plan.result_value}."
        elif any(o.get("status") == "unverified" for o in outcomes):
            # Invokes often land as ACTION_EXECUTED_UNVERIFIED (display postconditions
            # are hard to assert on Calculator). Sequence still ran.
            speak = "Listo."
        return {
            "plan": plan.to_dict(),
            "outcomes": outcomes,
            "speak_text": speak,
            "status": plan.status,
            "route": "desktop_plan",
            "result_value": plan.result_value,
            "expression": plan.expression,
        }
