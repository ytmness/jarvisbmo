from __future__ import annotations

from datetime import timedelta
from typing import Any

from jarvis_contracts.ids import new_id
from jarvis_memory_contracts.errors import MemoryErrorCode
from jarvis_memory_contracts.models import (
    MemoryCommitResult,
    MemoryNoteType,
    MemoryOperation,
    MemoryProposal,
    MemorySearchQuery,
    MemorySensitivity,
    MemorySource,
    utc_now,
)
from jarvis_core.memory.context import MemoryContextBuilder
from jarvis_core.memory.index import MemoryIndex
from jarvis_core.memory.secrets import scan_text


class MemoryService:
    def __init__(
        self,
        *,
        backend: Any,
        index: MemoryIndex | None = None,
        bus: Any | None = None,
        proposal_store: dict[str, MemoryProposal] | None = None,
        action_registry: Any | None = None,
    ) -> None:
        self.backend = backend
        self.index = index
        self.bus = bus
        self.proposals = proposal_store if proposal_store is not None else {}
        self.action_registry = action_registry
        self.context_builder = MemoryContextBuilder()

    async def status(self) -> dict[str, Any]:
        st = await self.backend.status()
        if self.index:
            st["index"] = self.index.status()
        return st

    async def init_vault(self) -> dict[str, Any]:
        result = await self.backend.init_vault()
        await self.rebuild_index()
        return result

    async def rebuild_index(self) -> dict[str, Any]:
        if self.index is None:
            return {"indexed": 0, "skipped": True}
        notes = await self.backend.list_notes()
        rows = []
        for ref in notes:
            body = ""
            if ref.sensitivity != MemorySensitivity.RESTRICTED and not str(ref.note_id).startswith("ext:"):
                try:
                    raw = await self.backend.read_raw(ref.note_id)
                    # strip frontmatter lightly
                    if raw.startswith("---"):
                        parts = raw.split("---", 2)
                        body = parts[2] if len(parts) > 2 else raw
                    else:
                        body = raw
                except Exception:
                    body = ""
            scan = scan_text(body)
            sens = MemorySensitivity.RESTRICTED.value if scan.matched else ref.sensitivity.value
            rows.append(
                {
                    "note_id": ref.note_id,
                    "relative_path": ref.relative_path,
                    "title": ref.title,
                    "note_type": str(ref.note_type) if ref.note_type else None,
                    "sensitivity": sens,
                    "content_hash": ref.content_hash,
                    "tags": ref.tags,
                    "updated_at": ref.updated_at.isoformat() if ref.updated_at else None,
                    "body": "" if sens == MemorySensitivity.RESTRICTED.value else body,
                }
            )
        return self.index.rebuild(rows)

    async def search(self, args: dict[str, Any]) -> dict[str, Any]:
        query = MemorySearchQuery(**{k: v for k, v in args.items() if k != "_action_id"})
        notes = {n.note_id: n for n in await self.backend.list_notes()}
        if self.index and self.index.status().get("notes", 0) > 0:
            results = self.index.search(query, notes)
        else:
            results = await self.backend.search(query)
        pack = self.context_builder.build(
            results,
            request_id=query.request_id,
            sensitivity_ceiling=query.sensitivity_ceiling,
        )
        return {
            "results": [r.model_dump(mode="json") for r in results],
            "context_pack": pack.model_dump(mode="json"),
            "restricted_hits": pack.redactions,
        }

    async def read(self, args: dict[str, Any]) -> dict[str, Any]:
        return await self.backend.get_note(args["note_id"], include_body=bool(args.get("include_body")))

    async def open_note(self, args: dict[str, Any]) -> dict[str, Any]:
        from jarvis_obsidian.ux.status import detect_obsidian_status
        from jarvis_obsidian.ux.uri import ObsidianUriAdapter

        note = await self.backend.get_note(args["note_id"], include_body=False)
        rel = note["note"]["relative_path"]
        status = detect_obsidian_status(None)
        vault_name = "Jarvis Vault"
        uri = ObsidianUriAdapter(vault_name).open_note(rel)
        opened = False
        if status.get("uri_registered"):
            try:
                import os

                os.startfile(uri)  # type: ignore[attr-defined]
                opened = True
            except Exception:
                opened = False
        return {"uri": uri, "opened": opened, "obsidian": status, "note": note["note"]}

    async def propose(self, args: dict[str, Any]) -> dict[str, Any]:
        scan = scan_text(str(args.get("summary_seed") or ""))
        sensitivity = MemorySensitivity(args.get("sensitivity") or "normal")
        if scan.matched:
            sensitivity = MemorySensitivity.RESTRICTED
        op = MemoryOperation(args.get("operation") or "create_note")
        title = args.get("title") or _title_from_seed(str(args.get("summary_seed") or ""))
        content = str(args.get("summary_seed") or "")
        if sensitivity == MemorySensitivity.RESTRICTED:
            return {
                "error_code": MemoryErrorCode.MEMORY_RESTRICTED.value,
                "message": "Refusing to store detected secrets in human memory",
            }
        expected_hash = None
        target = args.get("target_note_id")
        if op == MemoryOperation.APPEND_MANAGED_SECTION and target:
            expected_hash = await self.backend.content_hash(target)
        proposal = MemoryProposal(
            operation=op,
            target_note_id=target,
            proposed_title=title,
            proposed_content=content,
            reason=str(args.get("reason") or "user_explicit"),
            candidate_folder=str(args.get("candidate_folder") or "Decisions"),
            note_type=MemoryNoteType(args.get("note_type") or "decision"),
            sensitivity=sensitivity,
            source=MemorySource(args.get("source") or "user_explicit"),
            managed_block_id=args.get("managed_block_id"),
            expected_current_hash=expected_hash,
            preview=f"Guardar como {args.get('note_type') or 'decision'}: {title}",
            expires_at=utc_now() + timedelta(minutes=15),
        )
        self.proposals[proposal.proposal_id] = proposal
        return {
            "proposal": proposal.model_dump(mode="json"),
            "requires_confirmation": True,
        }

    async def commit(self, args: dict[str, Any], *, action_id: str) -> dict[str, Any]:
        proposal_id = args.get("proposal_id")
        proposal = self.proposals.get(proposal_id)
        if proposal is None:
            return {"error_code": MemoryErrorCode.MEMORY_PROPOSAL_NOT_FOUND.value, "verification": "unverified"}
        if proposal.expires_at < utc_now():
            return {"error_code": MemoryErrorCode.MEMORY_PROPOSAL_EXPIRED.value, "verification": "unverified"}
        if proposal.operation == MemoryOperation.CREATE_NOTE:
            result = await self.backend.create_note(proposal, action_id=action_id)
        elif proposal.operation == MemoryOperation.APPEND_MANAGED_SECTION:
            # revalidate hash
            if proposal.target_note_id and proposal.expected_current_hash:
                current = await self.backend.content_hash(proposal.target_note_id)
                if current != proposal.expected_current_hash:
                    return {
                        "error_code": MemoryErrorCode.MEMORY_TARGET_CHANGED.value,
                        "verification": "unverified",
                    }
            result = await self.backend.append_managed_section(proposal, action_id=action_id)
        else:
            return {"error_code": MemoryErrorCode.MEMORY_OPERATION_DENIED.value, "verification": "unverified"}
        if self.action_registry is not None:
            self.action_registry.register_memory(action_id, result)
        await self.rebuild_index()
        self.proposals.pop(proposal_id, None)
        return {
            "commit": result.model_dump(mode="json"),
            "verification": result.verification.value,
        }

    async def undo(self, args: dict[str, Any]) -> dict[str, Any]:
        action_id = args["action_id"]
        out = await self.backend.undo(action_id)
        await self.rebuild_index()
        return out


def _title_from_seed(seed: str) -> str:
    line = seed.strip().splitlines()[0] if seed.strip() else "Memory"
    return line[:120]
