"""Windows integration — Phase 1 stub only. No real automation."""

from typing import Protocol


class WindowsPort(Protocol):
    async def list_windows(self) -> list[dict]: ...

    async def focus_window(self, window_id: str) -> None: ...


class NotImplementedWindows:
    async def list_windows(self) -> list[dict]:
        raise NotImplementedError("Windows automation is not implemented in Phase 1")

    async def focus_window(self, window_id: str) -> None:
        raise NotImplementedError("Windows automation is not implemented in Phase 1")
