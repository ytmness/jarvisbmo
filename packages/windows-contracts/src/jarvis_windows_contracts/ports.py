from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from jarvis_windows_contracts.models import (
    ExecutableDescriptor,
    UIElementRef,
    UISelector,
    VolumeState,
    WindowRef,
)


@runtime_checkable
class WindowsAutomationBackend(Protocol):
    """Port implemented by real and fake Windows backends. Never import win32 libs here."""

    async def status(self) -> dict[str, Any]: ...

    async def list_applications(self) -> list[dict[str, Any]]: ...

    async def list_windows(self, *, include_minimized: bool = False, name_contains: str | None = None) -> list[WindowRef]: ...

    async def get_active_window(self) -> WindowRef | None: ...

    async def revalidate_window(self, window: WindowRef) -> WindowRef: ...

    async def open_application(self, descriptor: ExecutableDescriptor, args: list[str] | None = None) -> WindowRef: ...

    async def focus_window(self, window: WindowRef) -> WindowRef: ...

    async def close_window_safe(self, window: WindowRef) -> dict[str, Any]: ...

    async def inspect_ui(
        self,
        window: WindowRef,
        *,
        max_depth: int = 4,
        max_nodes: int = 200,
    ) -> list[UIElementRef]: ...

    async def find_ui(self, window: WindowRef, selector: UISelector) -> UIElementRef: ...

    async def invoke_ui(self, window: WindowRef, element: UIElementRef) -> dict[str, Any]: ...

    async def set_value_ui(self, window: WindowRef, element: UIElementRef, value: str) -> dict[str, Any]: ...

    async def select_ui(self, window: WindowRef, element: UIElementRef) -> dict[str, Any]: ...

    async def toggle_ui(self, window: WindowRef, element: UIElementRef) -> dict[str, Any]: ...

    async def get_volume(self) -> VolumeState: ...

    async def set_volume(self, level: int, muted: bool | None = None) -> VolumeState: ...
