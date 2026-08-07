from __future__ import annotations

from jarvis_windows_contracts.errors import WindowsErrorCode
from jarvis_windows_contracts.models import UIElementRef, UISelector


class SelectorError(Exception):
    def __init__(self, code: WindowsErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def match_elements(elements: list[UIElementRef], selector: UISelector) -> list[UIElementRef]:
    matches: list[UIElementRef] = []
    for el in elements:
        if selector.automation_id and el.automation_id != selector.automation_id:
            continue
        if selector.control_type and (el.control_type or "").lower() != selector.control_type.lower():
            continue
        if selector.name and (el.name or "") != selector.name:
            continue
        if selector.class_name and (el.class_name or "") != selector.class_name:
            continue
        matches.append(el)
    if selector.index is not None:
        if not selector.allow_index:
            raise SelectorError(
                WindowsErrorCode.ACTION_NOT_ALLOWED,
                "index selectors require allow_index in manifest",
            )
        if 0 <= selector.index < len(matches):
            return [matches[selector.index]]
        return []
    return matches


def resolve_one(elements: list[UIElementRef], selector: UISelector) -> UIElementRef:
    matches = match_elements(elements, selector)
    if len(matches) == 0:
        raise SelectorError(WindowsErrorCode.UIA_ELEMENT_NOT_FOUND, "no matching element")
    if len(matches) > 1:
        raise SelectorError(WindowsErrorCode.UIA_ELEMENT_AMBIGUOUS, f"{len(matches)} matches")
    return matches[0]
