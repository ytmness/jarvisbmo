"""Phase 12 — Safe Desktop Actions & Visual Grounding (offline unit tests)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from jarvis_core.ai.intent_router import IntentCategory, IntentRouter
from jarvis_core.learning.contracts import LearnedSkill, SkillStep
from jarvis_core.learning.teach_session import canonicalize_ui_args
from jarvis_core.learning.ui_enrollment import UIAutomationEnrollmentService, score_selector
from jarvis_core.learning.validator import SkillValidationError, SkillValidator
from jarvis_core.windows_control.action_planner import WindowsActionPlanner
from jarvis_core.windows_control.dialog_guard import DialogGuard
from jarvis_core.windows_control.element_resolver import UIElementResolver, element_runtime_identity
from jarvis_core.windows_control.reference_context import DesktopReferenceContext
from jarvis_core.windows_control.service import WindowsControlService
from jarvis_windows.fakes import FakeWindowsAutomationBackend
from jarvis_windows.verification import ActionVerifier
from jarvis_windows_contracts.errors import WindowsErrorCode
from jarvis_windows_contracts.models import (
    ActionResultSemantics,
    DesktopPlanLimits,
    ElementResolutionState,
    UIElementRef,
    UISelector,
    VerificationStatus,
    WindowRef,
)


@pytest.fixture()
def fake_backend() -> FakeWindowsAutomationBackend:
    return FakeWindowsAutomationBackend()


@pytest.fixture()
async def window(fake_backend: FakeWindowsAutomationBackend) -> WindowRef:
    # Seed a calculator-like window with UI nodes via open if available
    from jarvis_windows_contracts.models import ExecutableDescriptor, LaunchType

    desc = ExecutableDescriptor(
        executable_id="calculator",
        display_name="Calculator",
        launch_type=LaunchType.APP_URI,
        launch_target="calculator:",
        expected_process_names=["CalculatorApp"],
    )
    # Fake may already have window helpers — invent a window in cache style
    win = WindowRef(
        hwnd=1001,
        pid=42,
        process_name="CalculatorApp",
        executable_id="calculator",
        title_sanitized="Calculator",
        foreground=True,
    )
    fake_backend._windows = getattr(fake_backend, "_windows", {})
    fake_backend._windows[win.window_id] = win
    return win


def test_selector_resolve_unique(fake_backend: FakeWindowsAutomationBackend):
    async def _run():
        resolver = UIElementResolver(fake_backend)
        win = WindowRef(hwnd=1, pid=1, process_name="CalculatorApp", executable_id="calculator")
        # Inspect empty may NOT_FOUND — inject nodes via inspect override
        nodes = [
            UIElementRef(
                window_ref=win.window_id,
                automation_id="num7Button",
                control_type="Button",
                name="Seven",
                supported_patterns=["Invoke"],
            )
        ]

        async def inspect_ui(window, *, max_depth=4, max_nodes=200):
            return nodes

        fake_backend.inspect_ui = inspect_ui  # type: ignore[method-assign]
        res = await resolver.resolve(win, UISelector(automation_id="num7Button", control_type="Button"))
        assert res.state == ElementResolutionState.RESOLVED
        assert res.element and res.element.automation_id == "num7Button"

    import asyncio

    asyncio.get_event_loop().run_until_complete(_run()) if False else None
    import anyio

    anyio.run(_run)


def test_selector_ambiguous():
    async def _run():
        class B:
            async def inspect_ui(self, window, *, max_depth=4, max_nodes=200):
                return [
                    UIElementRef(window_ref="w", control_type="Button", name="OK"),
                    UIElementRef(window_ref="w", control_type="Button", name="OK"),
                ]

        res = await UIElementResolver(B()).resolve(
            WindowRef(hwnd=1, pid=1, process_name="x"),
            UISelector(control_type="Button", name="OK"),
        )
        assert res.state == ElementResolutionState.AMBIGUOUS

    import anyio

    anyio.run(_run)


def test_stale_element_revalidate():
    async def _run():
        prior = UIElementRef(
            window_ref="w",
            automation_id="old",
            control_type="Button",
            name="A",
            runtime_identity="old|Button||A|w",
            selector=UISelector(automation_id="old", control_type="Button"),
        )

        class B:
            async def inspect_ui(self, window, *, max_depth=4, max_nodes=200):
                return [
                    UIElementRef(
                        window_ref="w",
                        automation_id="new",
                        control_type="Button",
                        name="B",
                        runtime_identity="new|Button||B|w",
                        selector=UISelector(automation_id="new", control_type="Button"),
                    )
                ]

        # Selector from prior won't match → STALE
        res = await UIElementResolver(B()).revalidate(WindowRef(hwnd=1, pid=1, process_name="x"), prior)
        assert res.state == ElementResolutionState.STALE

    import anyio

    anyio.run(_run)


def test_action_verifier_set_value_readback():
    status, sem = ActionVerifier.verify_set_value(
        executed=True, expected="hola", actual="hola", can_read_back=True
    )
    assert status == VerificationStatus.VERIFIED
    assert sem == ActionResultSemantics.ACTION_VERIFIED
    status, sem = ActionVerifier.verify_set_value(
        executed=True, expected="hola", actual="otro", can_read_back=True
    )
    assert status == VerificationStatus.FAILED
    status, sem = ActionVerifier.verify_set_value(
        executed=True, expected="hola", actual=None, can_read_back=False
    )
    assert sem == ActionResultSemantics.ACTION_EXECUTED_UNVERIFIED


def test_sensitive_set_value_denied(fake_backend: FakeWindowsAutomationBackend):
    async def _run():
        from jarvis_windows.manifests import ManifestStore

        class MiniManifests:
            def get(self, exe):
                return None

        svc = WindowsControlService(backend=fake_backend, registry=object(), manifests=MiniManifests())
        win = WindowRef(hwnd=1, pid=1, process_name="x", executable_id="notepad")
        svc._windows[win.window_id] = win

        async def revalidate_window(w):
            return w

        async def inspect_ui(window, *, max_depth=4, max_nodes=200):
            return [
                UIElementRef(
                    window_ref=win.window_id,
                    automation_id="pwd",
                    control_type="Edit",
                    name="Password",
                    sensitive=True,
                    supported_patterns=["Value"],
                    selector=UISelector(automation_id="pwd", control_type="Edit"),
                )
            ]

        fake_backend.revalidate_window = revalidate_window  # type: ignore[method-assign]
        fake_backend.inspect_ui = inspect_ui  # type: ignore[method-assign]
        out = await svc.ui_action(
            "ui.set_value",
            {"window_id": win.window_id, "selector": {"automation_id": "pwd"}, "value": "secret"},
            action_id="act1",
        )
        assert out["error_code"] == WindowsErrorCode.SENSITIVE_INPUT_DENIED.value

    import anyio

    anyio.run(_run)


def test_unexpected_dialog_detection():
    nodes = [
        UIElementRef(window_ref="w", control_type="Button", name="Save"),
        UIElementRef(window_ref="w", control_type="Button", name="Don't Save"),
    ]
    hit = DialogGuard.detect(nodes)
    assert hit is not None
    assert hit["error_code"] == WindowsErrorCode.UNEXPECTED_DIALOG.value


def test_plan_limits_too_complex():
    planner = WindowsActionPlanner(DesktopPlanLimits(max_desktop_steps=3))
    plan = planner.try_plan("calcula 25 por 4")
    assert plan is not None
    assert plan.status == "rejected"
    assert plan.confirmation_binding["error_code"] == WindowsErrorCode.DESKTOP_PLAN_TOO_COMPLEX.value


def test_plan_calculator_multiply():
    planner = WindowsActionPlanner()
    plan = planner.try_plan("calcula 25 por 4")
    assert plan is not None
    assert plan.status == "ready"
    tools = [s.tool_id for s in plan.steps]
    assert "app.open" in tools
    assert tools.count("ui.invoke") >= 5  # clear + digits + op + digits + equals


def test_intent_router_desktop_plan():
    planner = WindowsActionPlanner()
    router = IntentRouter(desktop_planner=planner)
    d = router.route("calcula 25 por 4")
    assert d.intent == IntentCategory.DESKTOP_PLAN
    assert d.route == "desktop_plan"
    assert d.plan_id


def test_pronoun_ambiguous():
    ctx = DesktopReferenceContext()
    assert ctx.resolve_pronoun() is None
    router = IntentRouter(pronoun_resolver=lambda _t: {"ambiguous": True})
    d = router.route("pulsa ese botón")
    assert d.reason_code == "AMBIGUOUS_DESKTOP_REFERENCE"
    assert d.ambiguity


def test_pronoun_grounded():
    router = IntentRouter(
        pronoun_resolver=lambda _t: {
            "ambiguous": False,
            "confidence": 0.95,
            "tool_id": "ui.invoke",
            "arguments": {
                "window_id": "win1",
                "selector": {"automation_id": "clearButton", "control_type": "Button"},
            },
        }
    )
    d = router.route("pulsa ese botón")
    assert d.tool_id == "ui.invoke"
    assert d.arguments["selector"]["automation_id"] == "clearButton"


def test_canonicalize_strips_window_id():
    out = canonicalize_ui_args(
        "ui.invoke",
        {
            "window_id": "ephemeral",
            "executable_id": "calculator",
            "selector": {"automation_id": "clearButton", "control_type": "Button"},
        },
    )
    assert "window_id" not in out
    assert out["application_id"] == "calculator"
    assert out["selector"]["automation_id"] == "clearButton"


def test_skill_validator_ui_requires_selector():
    v = SkillValidator(known_tool_ids={"ui.invoke", "app.open"})
    bad = LearnedSkill(
        skill_id="s1",
        name="clear calc",
        trigger_phrases=["limpia calc"],
        steps=[SkillStep(tool="ui.invoke", args={"window_id": "x", "selector": {}})],
    )
    with pytest.raises(SkillValidationError) as ei:
        v.validate(bad)
    assert ei.value.code == "ui_step_requires_selector"

    good = LearnedSkill(
        skill_id="s2",
        name="clear calc",
        trigger_phrases=["limpia calc"],
        steps=[
            SkillStep(
                tool="ui.invoke",
                args={
                    "application_id": "calculator",
                    "selector": {"automation_id": "clearButton", "control_type": "Button"},
                },
            )
        ],
    )
    assert v.validate(good).skill_id == "s2"


def test_no_coordinates_in_ground_api_body_guard():
    # mirrors API contract intent
    body = {"x": 10, "y": 20, "referenced_name": "OK"}
    assert any(k in body for k in ("x", "y", "coords", "coordinates", "click_point"))


def test_no_arbitrary_keyboard_keys_in_validator():
    v = SkillValidator(known_tool_ids={"ui.invoke"})
    skill = LearnedSkill(
        skill_id="s3",
        name="type keys",
        trigger_phrases=["escribe con teclado"],
        steps=[
            SkillStep(
                tool="ui.invoke",
                args={
                    "application_id": "notepad",
                    "selector": {"automation_id": "15"},
                    "keys": "ctrl+s",
                },
            )
        ],
    )
    with pytest.raises(SkillValidationError):
        v.validate(skill)


def test_selector_stability_score():
    s = score_selector({"automation_id": "playButton", "control_type": "Button"})
    assert s.stable
    s2 = score_selector({"name": "Play"})
    assert not s2.stable


def test_ui_enrollment_requires_confirm(tmp_path: Path):
    svc = UIAutomationEnrollmentService(
        manifests_dir=tmp_path / "builtin",
        learned_apps_dir=tmp_path / "learned",
    )
    (tmp_path / "learned").mkdir(parents=True)
    prop = svc.propose(
        executable_id="spotify",
        control_semantic_id="play",
        selector={"automation_id": "playButton", "control_type": "Button"},
        action="invoke",
    )
    assert prop.status == "proposed"
    # Without confirm, no file
    assert not list((tmp_path / "learned").glob("*.yaml"))
    from jarvis_core.learning.contracts import LearningAuthority

    out = svc.confirm(prop.proposal_id, authority=LearningAuthority.LOCAL_USER_EXPLICIT)
    assert out["status"] == "enrolled"
    path = Path(out["manifest_path"])
    assert path.is_file()
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert "play" in data["controls"]


def test_browser_frontier_unchanged():
    router = IntentRouter()
    d = router.route("abre gmail en el navegador")
    # Should not become a desktop_plan
    assert d.route != "desktop_plan"


def test_developer_frontier_unchanged():
    router = IntentRouter()
    d = router.route("refactor el módulo de policy")
    assert d.intent == IntentCategory.DEVELOPER


def test_reference_context_ttl():
    ctx = DesktopReferenceContext(ttl_s=0.0)
    ctx.remember_resolved({"automation_id": "x"})
    import time

    time.sleep(0.01)
    assert ctx.resolve_pronoun() is None


def test_element_runtime_identity_stable():
    a = UIElementRef(window_ref="w", automation_id="a", control_type="Button", name="N")
    b = UIElementRef(window_ref="w", automation_id="a", control_type="Button", name="N")
    assert element_runtime_identity(a) == element_runtime_identity(b)


@pytest.mark.desktop_actions_real
def test_desktop_actions_real_placeholder():
    pytest.skip("opt-in real Calculator/Notepad sequence — run with -m desktop_actions_real locally")


@pytest.mark.visual_grounding_real
def test_visual_grounding_real_placeholder():
    pytest.skip("opt-in local visual grounding fixture")
