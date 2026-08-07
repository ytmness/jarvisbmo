"""Obsidian integration — Phase 1 stub only. No vault writes."""

from typing import Protocol


class ObsidianPort(Protocol):
    async def search(self, query: str) -> list[dict]: ...

    async def upsert(self, path: str, content: str) -> None: ...


class NotImplementedObsidian:
    async def search(self, query: str) -> list[dict]:
        raise NotImplementedError("Obsidian integration is not implemented in Phase 1")

    async def upsert(self, path: str, content: str) -> None:
        raise NotImplementedError("Obsidian integration is not implemented in Phase 1")
