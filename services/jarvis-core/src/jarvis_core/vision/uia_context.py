from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from jarvis_windows.sanitize import is_sensitive_control, redact_element_name
from jarvis_windows_contracts.models import UIElementRef, WindowRef
from jarvis_windows_contracts.ports import WindowsAutomationBackend

_STRUCTURAL_PURPOSE_RE = re.compile(
    r"(?i)\b("
    r"abierto|est[aá]\s+abierto|is\s+open|opened|"
    r"cerrado|is\s+closed|visible|running|activo|active"
    r")\b"
)


@dataclass
class UIAContextResult:
    structural_only: bool
    answer: str | None = None
    uia_summary: str = ""
    relevant_elements: list[UIElementRef] | None = None
    metadata: dict[str, Any] | None = None


class UIAContextBuilder:
    """Prefer structural UIA answers; fall back to limited summary for vision packs."""

    def __init__(
        self,
        *,
        windows_backend: WindowsAutomationBackend,
        max_depth: int = 4,
        max_nodes: int = 120,
    ) -> None:
        self.windows_backend = windows_backend
        self.max_depth = max_depth
        self.max_nodes = max_nodes

    @staticmethod
    def purpose_is_structural(purpose: str) -> bool:
        return bool(_STRUCTURAL_PURPOSE_RE.search(purpose or ""))

    async def build(
        self,
        window: WindowRef,
        *,
        purpose: str,
        include_uia: bool = True,
    ) -> UIAContextResult:
        if not include_uia:
            return UIAContextResult(structural_only=False, uia_summary="", relevant_elements=[])

        nodes = await self.windows_backend.inspect_ui(
            window,
            max_depth=self.max_depth,
            max_nodes=self.max_nodes,
        )
        sanitized = [self._sanitize_element(window.window_id, n) for n in nodes]

        if self.purpose_is_structural(purpose):
            answer = self._structural_answer(window, sanitized, purpose)
            if answer is not None:
                return UIAContextResult(
                    structural_only=True,
                    answer=answer,
                    uia_summary=self._summarize(window, sanitized[:12]),
                    relevant_elements=sanitized[:12],
                    metadata={"node_count": len(nodes)},
                )

        summary = self._summarize(window, sanitized)
        relevant = self._select_relevant(sanitized, purpose)
        return UIAContextResult(
            structural_only=False,
            uia_summary=summary,
            relevant_elements=relevant,
            metadata={"node_count": len(nodes)},
        )

    def _structural_answer(
        self,
        window: WindowRef,
        nodes: list[UIElementRef],
        purpose: str,
    ) -> str | None:
        purpose_l = purpose.lower()
        if any(k in purpose_l for k in ("abierto", "open", "activo", "active", "running")):
            if window.visible and not window.minimized:
                interactive = [n for n in nodes if n.is_enabled and not n.is_offscreen]
                if interactive:
                    return f"Window '{window.title_sanitized}' appears open with {len(interactive)} interactive elements."
                return f"Window '{window.title_sanitized}' appears open."
            return f"Window '{window.title_sanitized}' is not visibly open."
        if any(k in purpose_l for k in ("cerrado", "closed")):
            return (
                f"Window '{window.title_sanitized}' is still present."
                if window.visible
                else f"Window '{window.title_sanitized}' is not visible."
            )
        return None

    @staticmethod
    def _sanitize_element(window_id: str, node: UIElementRef) -> UIElementRef:
        sensitive = node.sensitive or is_sensitive_control(
            is_password=False,
            name=node.name,
            control_type=node.control_type,
            automation_id=node.automation_id,
        )
        return node.model_copy(
            update={
                "window_ref": window_id,
                "name": redact_element_name(node.name, sensitive),
                "sensitive": sensitive,
            }
        )

    @staticmethod
    def _summarize(window: WindowRef, nodes: list[UIElementRef]) -> str:
        lines = [
            f"window={window.title_sanitized} process={window.process_name}",
            f"elements={len(nodes)}",
        ]
        for node in nodes[:20]:
            label = node.control_type or "Control"
            name = node.name or node.automation_id or node.element_id
            flag = " sensitive" if node.sensitive else ""
            lines.append(f"- {label}: {name}{flag}")
        if len(nodes) > 20:
            lines.append(f"... ({len(nodes) - 20} more)")
        return "\n".join(lines)

    @staticmethod
    def _select_relevant(nodes: list[UIElementRef], purpose: str) -> list[UIElementRef]:
        tokens = {t for t in re.split(r"\W+", purpose.lower()) if len(t) >= 3}
        if not tokens:
            return [n for n in nodes if not n.sensitive][:15]
        scored: list[tuple[int, UIElementRef]] = []
        for node in nodes:
            if node.sensitive:
                continue
            blob = " ".join(
                x.lower()
                for x in (node.name, node.automation_id, node.control_type)
                if x
            )
            score = sum(1 for t in tokens if t in blob)
            if score:
                scored.append((score, node))
        scored.sort(key=lambda x: (-x[0], x[1].element_id))
        if scored:
            return [n for _, n in scored[:15]]
        return [n for n in nodes if not n.sensitive][:15]
