from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any
from uuid import uuid4

from jarvis_memory_contracts.errors import MemoryErrorCode
from jarvis_memory_contracts.models import (
    MemoryCommitResult,
    MemoryNoteRef,
    MemoryNoteType,
    MemoryProposal,
    MemorySearchQuery,
    MemorySearchResult,
    MemorySensitivity,
    MemorySource,
    VerificationStatus,
    utc_now,
)
from jarvis_obsidian.backend import BackendError, content_hash
from jarvis_obsidian.managed_blocks import append_or_create_block


class FakeMemoryBackend:
    """In-memory MemoryBackend for default tests (no filesystem vault)."""

    def __init__(self) -> None:
        self.notes: dict[str, dict[str, Any]] = {}
        self.undo_log: dict[str, dict[str, Any]] = {}
        self.initialized = False
        self.vault_path = Path("/tmp/fake-jarvis-vault")

    async def status(self) -> dict[str, Any]:
        return {
            "configured": True,
            "exists": self.initialized,
            "initialized": self.initialized,
            "vault_path": str(self.vault_path),
            "mode": "fake",
            "note_count": len(self.notes),
        }

    async def init_vault(self) -> dict[str, Any]:
        self.initialized = True
        if not self.notes:
            nid = str(uuid4())
            self.notes[nid] = {
                "note_id": nid,
                "relative_path": "Jarvis/About.md",
                "title": "About",
                "note_type": MemoryNoteType.REFERENCE.value,
                "sensitivity": MemorySensitivity.NORMAL.value,
                "source": MemorySource.JARVIS_SUMMARY.value,
                "tags": ["jarvis"],
                "body": "# About\n\nFake vault.\n",
                "created_at": utc_now().isoformat(),
                "updated_at": utc_now().isoformat(),
            }
            self.notes[nid]["content_hash"] = content_hash(self._raw(self.notes[nid]))
        return await self.status()

    async def list_notes(self) -> list[MemoryNoteRef]:
        return [self._ref(n) for n in self.notes.values()]

    async def get_note(self, note_id: str, *, include_body: bool = False) -> dict[str, Any]:
        n = self.notes.get(note_id)
        if not n:
            raise BackendError(MemoryErrorCode.MEMORY_NOTE_NOT_FOUND, note_id)
        out: dict[str, Any] = {"note": self._ref(n).model_dump(mode="json")}
        if include_body:
            if n["sensitivity"] == MemorySensitivity.RESTRICTED.value:
                out["error_code"] = MemoryErrorCode.MEMORY_RESTRICTED.value
                out["body"] = None
            else:
                out["body"] = n["body"]
        return out

    async def search(self, query: MemorySearchQuery) -> list[MemorySearchResult]:
        q = query.query.lower()
        out: list[MemorySearchResult] = []
        for n in self.notes.values():
            if _rank(n["sensitivity"]) > _rank(query.sensitivity_ceiling.value):
                continue
            blob = f"{n['title']} {n['relative_path']} {n['body']}".lower()
            if q not in blob:
                continue
            ref = self._ref(n)
            snippet = n["body"][: query.max_snippet_chars]
            if n["sensitivity"] == MemorySensitivity.RESTRICTED.value:
                continue
            out.append(
                MemorySearchResult(
                    note=ref,
                    heading=n["title"],
                    snippet=snippet,
                    relevance=1.0,
                    match_type="fulltext",
                    source_path=n["relative_path"],
                    content_hash=n["content_hash"],
                )
            )
            if len(out) >= query.max_results:
                break
        return out

    async def create_note(self, proposal: MemoryProposal, *, action_id: str) -> MemoryCommitResult:
        await self.init_vault()
        note_id = str(uuid4())
        rel = proposal.relative_path or f"{proposal.candidate_folder}/{proposal.proposed_title or 'note'}.md"
        body = f"# {proposal.proposed_title}\n\n{proposal.proposed_content}\n"
        n = {
            "note_id": note_id,
            "relative_path": rel,
            "title": proposal.proposed_title or "Untitled",
            "note_type": proposal.note_type.value,
            "sensitivity": proposal.sensitivity.value,
            "source": proposal.source.value,
            "tags": ["jarvis"],
            "body": body,
            "created_at": utc_now().isoformat(),
            "updated_at": utc_now().isoformat(),
        }
        n["content_hash"] = content_hash(self._raw(n))
        self.notes[note_id] = n
        self.undo_log[action_id] = {"kind": "create", "note_id": note_id, "resulting_hash": n["content_hash"]}
        return MemoryCommitResult(
            note=self._ref(n),
            previous_hash=None,
            resulting_hash=n["content_hash"],
            verification=VerificationStatus.VERIFIED,
            action_id=action_id,
            undo_available=True,
        )

    async def append_managed_section(self, proposal: MemoryProposal, *, action_id: str) -> MemoryCommitResult:
        n = self.notes.get(proposal.target_note_id or "")
        if not n:
            raise BackendError(MemoryErrorCode.MEMORY_NOTE_NOT_FOUND, "target")
        prev_hash = n["content_hash"]
        if proposal.expected_current_hash and proposal.expected_current_hash != prev_hash:
            raise BackendError(MemoryErrorCode.MEMORY_TARGET_CHANGED, "hash mismatch")
        prev_body = n["body"]
        n["body"] = append_or_create_block(
            n["body"], proposal.managed_block_id or "decision-history", proposal.proposed_content
        )
        n["updated_at"] = utc_now().isoformat()
        n["content_hash"] = content_hash(self._raw(n))
        self.undo_log[action_id] = {
            "kind": "update",
            "note_id": n["note_id"],
            "resulting_hash": n["content_hash"],
            "previous_body": prev_body,
            "previous_hash": prev_hash,
        }
        return MemoryCommitResult(
            note=self._ref(n),
            previous_hash=prev_hash,
            resulting_hash=n["content_hash"],
            verification=VerificationStatus.VERIFIED,
            action_id=action_id,
            undo_available=True,
        )

    async def undo(self, action_id: str) -> dict[str, Any]:
        meta = self.undo_log.get(action_id)
        if not meta:
            raise BackendError(MemoryErrorCode.MEMORY_PROPOSAL_NOT_FOUND, "undo")
        n = self.notes.get(meta["note_id"])
        if meta["kind"] == "create":
            if not n or n["content_hash"] != meta["resulting_hash"]:
                raise BackendError(MemoryErrorCode.MEMORY_UNDO_CONFLICT, "conflict")
            del self.notes[meta["note_id"]]
            return {"undone": True, "kind": "create"}
        if not n or n["content_hash"] != meta["resulting_hash"]:
            raise BackendError(MemoryErrorCode.MEMORY_UNDO_CONFLICT, "conflict")
        n["body"] = meta["previous_body"]
        n["content_hash"] = content_hash(self._raw(n))
        return {"undone": True, "kind": "update"}

    async def content_hash(self, note_id: str) -> str | None:
        n = self.notes.get(note_id)
        return n["content_hash"] if n else None

    async def read_raw(self, note_id: str) -> str:
        n = self.notes.get(note_id)
        if not n:
            raise BackendError(MemoryErrorCode.MEMORY_NOTE_NOT_FOUND, note_id)
        return self._raw(n)

    def seed_restricted(self, title: str, body: str) -> str:
        note_id = str(uuid4())
        n = {
            "note_id": note_id,
            "relative_path": f"Archive/{title}.md",
            "title": title,
            "note_type": MemoryNoteType.REFERENCE.value,
            "sensitivity": MemorySensitivity.RESTRICTED.value,
            "source": MemorySource.MANUAL.value,
            "tags": [],
            "body": body,
            "created_at": utc_now().isoformat(),
            "updated_at": utc_now().isoformat(),
        }
        n["content_hash"] = content_hash(self._raw(n))
        self.notes[note_id] = n
        self.initialized = True
        return note_id

    def mutate_hash(self, note_id: str) -> None:
        n = self.notes[note_id]
        n["body"] += "\n<!-- manual edit -->\n"
        n["content_hash"] = content_hash(self._raw(n))

    def _ref(self, n: dict[str, Any]) -> MemoryNoteRef:
        return MemoryNoteRef(
            note_id=n["note_id"],
            relative_path=n["relative_path"],
            note_type=n["note_type"],
            title=n["title"],
            sensitivity=MemorySensitivity(n["sensitivity"]),
            content_hash=n["content_hash"],
            source=n["source"],
            tags=list(n.get("tags") or []),
        )

    def _raw(self, n: dict[str, Any]) -> str:
        return (
            f"---\njarvis_id: {n['note_id']}\ntype: {n['note_type']}\ntitle: {n['title']}\n"
            f"sensitivity: {n['sensitivity']}\nsource: {n['source']}\n---\n\n{n['body']}"
        )


def _rank(value: str) -> int:
    return {"normal": 0, "private": 1, "restricted": 2}.get(value, 0)
