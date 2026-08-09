"""UIElementResolver — re-resolve and detect stale UI element refs before acting."""

from __future__ import annotations

from typing import Any

from jarvis_windows_contracts.errors import WindowsErrorCode
from jarvis_windows_contracts.models import (
    ElementResolution,
    ElementResolutionState,
    UIElementRef,
    UISelector,
)
from jarvis_windows.sanitize import is_sensitive_control
from jarvis_windows.selectors import SelectorError, match_elements


def element_runtime_identity(element: UIElementRef) -> str:
    parts = [
        element.automation_id or "",
        element.control_type or "",
        element.class_name or "",
        element.name or "",
        element.window_ref or "",
    ]
    return "|".join(parts)


class UIElementResolver:
    """Priority: AutomationId > ControlType > name > ancestry. Never silent first-match."""

    def __init__(self, backend: Any) -> None:
        self.backend = backend

    async def resolve(self, window: Any, selector: UISelector) -> ElementResolution:
        try:
            nodes = await self.backend.inspect_ui(window, max_depth=8, max_nodes=500)
        except Exception as exc:  # noqa: BLE001
            return ElementResolution(
                state=ElementResolutionState.UNSUPPORTED,
                reason_code=WindowsErrorCode.UIA_UNAVAILABLE.value,
                candidates=[],
            )
        try:
            ranked = self._rank_matches(nodes, selector)
            if not ranked:
                return ElementResolution(
                    state=ElementResolutionState.NOT_FOUND,
                    reason_code=WindowsErrorCode.UIA_ELEMENT_NOT_FOUND.value,
                )
            if len(ranked) > 1 and not self._is_exact_unique(ranked, selector):
                return ElementResolution(
                    state=ElementResolutionState.AMBIGUOUS,
                    candidates=ranked[:8],
                    reason_code=WindowsErrorCode.UIA_ELEMENT_AMBIGUOUS.value,
                )
            el = ranked[0]
            if el.runtime_identity is None:
                el = el.model_copy(update={"runtime_identity": element_runtime_identity(el)})
            return ElementResolution(state=ElementResolutionState.RESOLVED, element=el)
        except SelectorError as exc:
            state = (
                ElementResolutionState.AMBIGUOUS
                if exc.code == WindowsErrorCode.UIA_ELEMENT_AMBIGUOUS
                else ElementResolutionState.NOT_FOUND
            )
            return ElementResolution(state=state, reason_code=exc.code.value)

    async def revalidate(self, window: Any, prior: UIElementRef) -> ElementResolution:
        selector = prior.selector or UISelector(
            automation_id=prior.automation_id,
            control_type=prior.control_type,
            name=prior.name,
            class_name=prior.class_name,
        )
        resolution = await self.resolve(window, selector)
        if resolution.state != ElementResolutionState.RESOLVED or resolution.element is None:
            if resolution.state == ElementResolutionState.NOT_FOUND:
                return ElementResolution(
                    state=ElementResolutionState.STALE,
                    reason_code=WindowsErrorCode.UI_ELEMENT_STALE.value,
                )
            return resolution
        current = resolution.element
        prior_id = prior.runtime_identity or element_runtime_identity(prior)
        current_id = current.runtime_identity or element_runtime_identity(current)
        if prior_id and current_id and prior_id != current_id:
            # AutomationId match with same control type is still considered stable
            if not (
                prior.automation_id
                and prior.automation_id == current.automation_id
                and (prior.control_type or "").lower() == (current.control_type or "").lower()
            ):
                return ElementResolution(
                    state=ElementResolutionState.STALE,
                    element=current,
                    reason_code=WindowsErrorCode.UIA_TARGET_CHANGED.value,
                )
        return ElementResolution(state=ElementResolutionState.RESOLVED, element=current)

    def _rank_matches(self, nodes: list[UIElementRef], selector: UISelector) -> list[UIElementRef]:
        # Prefer exact AutomationId matches first
        if selector.automation_id:
            exact = [n for n in nodes if n.automation_id == selector.automation_id]
            if selector.control_type:
                typed = [
                    n
                    for n in exact
                    if (n.control_type or "").lower() == selector.control_type.lower()
                ]
                if typed:
                    exact = typed
            if exact:
                return exact
        try:
            return match_elements(nodes, selector)
        except SelectorError:
            return []

    @staticmethod
    def _is_exact_unique(matches: list[UIElementRef], selector: UISelector) -> bool:
        if len(matches) != 1:
            return False
        return bool(selector.automation_id or selector.name)


def is_sensitive_for_set_value(element: UIElementRef) -> bool:
    if element.sensitive:
        return True
    return is_sensitive_control(
        is_password=False,
        name=element.name,
        control_type=element.control_type,
        automation_id=element.automation_id,
    )
