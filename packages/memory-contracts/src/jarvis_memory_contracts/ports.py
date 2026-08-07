from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from jarvis_memory_contracts.models import (
    MemoryCommitResult,
    MemoryNoteRef,
    MemoryOperation,
    MemoryProposal,
    MemorySearchQuery,
    MemorySearchResult,
)


@runtime_checkable
class MemoryBackend(Protocol):
    """Port for human memory backends. Core never imports filesystem/Obsidian here."""

    async def status(self) -> dict[str, Any]: ...

    async def init_vault(self) -> dict[str, Any]: ...

    async def list_notes(self) -> list[MemoryNoteRef]: ...

    async def get_note(self, note_id: str, *, include_body: bool = False) -> dict[str, Any]: ...

    async def search(self, query: MemorySearchQuery) -> list[MemorySearchResult]: ...

    async def create_note(self, proposal: MemoryProposal, *, action_id: str) -> MemoryCommitResult: ...

    async def append_managed_section(
        self, proposal: MemoryProposal, *, action_id: str
    ) -> MemoryCommitResult: ...

    async def undo(self, action_id: str) -> dict[str, Any]: ...

    async def content_hash(self, note_id: str) -> str | None: ...

    async def read_raw(self, note_id: str) -> str: ...
