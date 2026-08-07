from __future__ import annotations

import hashlib
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from jarvis_memory_contracts.errors import MemoryErrorCode
from jarvis_memory_contracts.models import (
    MemoryCommitResult,
    MemoryNoteRef,
    MemoryNoteType,
    MemoryOperation,
    MemoryProposal,
    MemorySearchQuery,
    MemorySearchResult,
    MemorySensitivity,
    MemorySource,
    VerificationStatus,
    utc_now,
)
from jarvis_obsidian.frontmatter import FrontmatterError, render_document, split_frontmatter
from jarvis_obsidian.managed_blocks import append_or_create_block
from jarvis_obsidian.vault import JARVIS_MARKER, VAULT_DIRS, VaultError, VaultLocator

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)
TAG_RE = re.compile(r"(?<!\w)#([A-Za-z0-9_/-]+)")


class BackendError(Exception):
    def __init__(self, code: MemoryErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def content_hash(text: str) -> str:
    return "sha256:" + hashlib.sha256((text or "").encode("utf-8")).hexdigest()


class ObsidianMarkdownBackend:
    def __init__(self, locator: VaultLocator, *, undo_dir: Path | None = None) -> None:
        self.locator = locator
        self.undo_dir = undo_dir
        self._undo_meta: dict[str, dict[str, Any]] = {}

    async def status(self) -> dict[str, Any]:
        return {
            "configured": self.locator.configured(),
            "exists": self.locator.exists(),
            "initialized": self.locator.is_initialized(),
            "vault_path": str(self.locator.root) if self.locator.root else None,
            "mode": "markdown",
        }

    async def init_vault(self) -> dict[str, Any]:
        root = self.locator.root
        if root is None:
            raise BackendError(MemoryErrorCode.MEMORY_VAULT_NOT_CONFIGURED, "no path")
        if root.exists() and any(root.iterdir()) and not (root / JARVIS_MARKER).exists():
            raise BackendError(
                MemoryErrorCode.MEMORY_OPERATION_DENIED,
                "path exists but is not a Jarvis vault",
            )
        root.mkdir(parents=True, exist_ok=True)
        for d in VAULT_DIRS:
            (root / d).mkdir(parents=True, exist_ok=True)
        marker = root / JARVIS_MARKER
        if not marker.exists():
            marker.write_text("jarvis_vault=1\n", encoding="utf-8")
        about = root / "Jarvis" / "About.md"
        if not about.exists():
            await self._write_new(
                about.relative_to(root).as_posix(),
                title="About Jarvis Memory",
                note_type=MemoryNoteType.REFERENCE,
                body="Jarvis human memory vault. Markdown is the source of truth.\n",
                note_id=str(uuid4()),
                source=MemorySource.JARVIS_SUMMARY,
            )
        policy = root / "Jarvis" / "Memory Policy.md"
        if not policy.exists():
            await self._write_new(
                policy.relative_to(root).as_posix(),
                title="Memory Policy",
                note_type=MemoryNoteType.PROCEDURE,
                body="No silent writes. Explicit confirmation required.\n",
                note_id=str(uuid4()),
                source=MemorySource.JARVIS_SUMMARY,
            )
        return await self.status()

    async def list_notes(self) -> list[MemoryNoteRef]:
        root = self.locator.require()
        notes: list[MemoryNoteRef] = []
        for path in root.rglob("*.md"):
            if ".obsidian" in path.parts:
                continue
            rel = path.relative_to(root).as_posix()
            try:
                notes.append(self._ref_from_file(path, rel))
            except Exception:
                continue
        return notes

    async def get_note(self, note_id: str, *, include_body: bool = False) -> dict[str, Any]:
        path, rel, meta, body, text = self._locate(note_id)
        ref = self._ref_from_meta(meta, rel, text)
        out: dict[str, Any] = {"note": ref.model_dump(mode="json")}
        if include_body:
            if ref.sensitivity == MemorySensitivity.RESTRICTED:
                out["error_code"] = MemoryErrorCode.MEMORY_RESTRICTED.value
                out["body"] = None
            else:
                out["body"] = body
        return out

    async def search(self, query: MemorySearchQuery) -> list[MemorySearchResult]:
        # Backend-level naive search used when index unavailable; service prefers FTS.
        results: list[MemorySearchResult] = []
        q = query.query.lower()
        for ref in await self.list_notes():
            if query.scopes and not any(ref.relative_path.startswith(s.rstrip("/") + "/") or ref.relative_path.startswith(s) for s in query.scopes):
                continue
            if _sensitivity_rank(ref.sensitivity) > _sensitivity_rank(query.sensitivity_ceiling):
                continue
            blob = f"{ref.title} {ref.relative_path} {' '.join(ref.tags)}".lower()
            if q not in blob:
                # peek body for non-restricted
                if ref.sensitivity == MemorySensitivity.RESTRICTED:
                    continue
                try:
                    raw = (self.locator.require() / ref.relative_path).read_text(encoding="utf-8")
                    _, body = split_frontmatter(raw)
                except Exception:
                    continue
                if q not in body.lower():
                    continue
                snippet = _snip(body, q, query.max_snippet_chars)
                match_type = "fulltext"
            else:
                snippet = ref.title
                match_type = "title" if q in (ref.title or "").lower() else "metadata"
            results.append(
                MemorySearchResult(
                    note=ref,
                    heading=ref.title,
                    snippet=snippet,
                    relevance=1.0 if match_type == "title" else 0.5,
                    match_type=match_type,  # type: ignore[arg-type]
                    source_path=ref.relative_path,
                    content_hash=ref.content_hash,
                )
            )
            if len(results) >= query.max_results:
                break
        return results

    async def create_note(self, proposal: MemoryProposal, *, action_id: str) -> MemoryCommitResult:
        root = self.locator.require()
        folder = (proposal.candidate_folder or "Decisions").strip("/\\")
        title = proposal.proposed_title or "Untitled"
        slug = _slug(title)
        rel = proposal.relative_path or f"{folder}/{slug}.md"
        path = self.locator.resolve_relative(rel)
        if path.exists():
            raise BackendError(MemoryErrorCode.MEMORY_CONFLICT, "file already exists")
        note_id = str(uuid4())
        text = self._render_new(
            note_id=note_id,
            title=title,
            note_type=proposal.note_type,
            body=proposal.proposed_content,
            sensitivity=proposal.sensitivity,
            source=proposal.source,
        )
        previous = None
        self._atomic_write(path, text)
        written = path.read_text(encoding="utf-8")
        digest = content_hash(written)
        if digest != content_hash(text):
            raise BackendError(MemoryErrorCode.INTERNAL_ERROR, "verification failed")
        ref = self._ref_from_file(path, rel)
        self._record_undo(
            action_id,
            kind="create",
            note_id=note_id,
            relative_path=rel,
            resulting_hash=digest,
            previous_text=None,
        )
        return MemoryCommitResult(
            note=ref,
            previous_hash=previous,
            resulting_hash=digest,
            verification=VerificationStatus.VERIFIED,
            action_id=action_id,
            undo_available=True,
        )

    async def append_managed_section(self, proposal: MemoryProposal, *, action_id: str) -> MemoryCommitResult:
        if not proposal.target_note_id:
            raise BackendError(MemoryErrorCode.MEMORY_NOTE_NOT_FOUND, "target required")
        path, rel, meta, body, text = self._locate(proposal.target_note_id)
        if not meta.get("jarvis_id"):
            raise BackendError(MemoryErrorCode.MEMORY_NOT_MANAGED, "note lacks jarvis_id")
        current = content_hash(text)
        if proposal.expected_current_hash and proposal.expected_current_hash != current:
            raise BackendError(MemoryErrorCode.MEMORY_TARGET_CHANGED, "hash mismatch")
        block_id = proposal.managed_block_id or "decision-history"
        new_body = append_or_create_block(body, block_id, proposal.proposed_content)
        meta["updated"] = utc_now().isoformat()
        new_text = render_document(meta, new_body)
        self._save_undo_snapshot(action_id, rel, text)
        self._atomic_write(path, new_text)
        written = path.read_text(encoding="utf-8")
        digest = content_hash(written)
        ref = self._ref_from_file(path, rel)
        self._record_undo(
            action_id,
            kind="update",
            note_id=str(meta["jarvis_id"]),
            relative_path=rel,
            resulting_hash=digest,
            previous_text=text,
        )
        return MemoryCommitResult(
            note=ref,
            previous_hash=current,
            resulting_hash=digest,
            verification=VerificationStatus.VERIFIED,
            action_id=action_id,
            undo_available=True,
        )

    async def undo(self, action_id: str) -> dict[str, Any]:
        meta = self._undo_meta.get(action_id)
        if meta is None and self.undo_dir:
            meta_path = self.undo_dir / f"{action_id}.json"
            if meta_path.exists():
                import json

                meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if not meta:
            raise BackendError(MemoryErrorCode.MEMORY_PROPOSAL_NOT_FOUND, "undo unknown")
        path = self.locator.resolve_relative(meta["relative_path"])
        if meta["kind"] == "create":
            if not path.exists():
                raise BackendError(MemoryErrorCode.MEMORY_UNDO_CONFLICT, "missing")
            current = content_hash(path.read_text(encoding="utf-8"))
            if current != meta["resulting_hash"]:
                raise BackendError(MemoryErrorCode.MEMORY_UNDO_CONFLICT, "edited after create")
            fm, _ = split_frontmatter(path.read_text(encoding="utf-8"))
            if str(fm.get("jarvis_id")) != meta["note_id"]:
                raise BackendError(MemoryErrorCode.MEMORY_UNDO_CONFLICT, "id mismatch")
            path.unlink()
            return {"undone": True, "kind": "create", "note_id": meta["note_id"]}
        # update
        prev = meta.get("previous_text")
        if prev is None and self.undo_dir:
            snap = self.undo_dir / f"{action_id}.md"
            if snap.exists():
                prev = snap.read_text(encoding="utf-8")
        if prev is None:
            raise BackendError(MemoryErrorCode.MEMORY_UNDO_CONFLICT, "snapshot missing")
        if not path.exists():
            raise BackendError(MemoryErrorCode.MEMORY_UNDO_CONFLICT, "missing")
        current = content_hash(path.read_text(encoding="utf-8"))
        if current != meta["resulting_hash"]:
            raise BackendError(MemoryErrorCode.MEMORY_UNDO_CONFLICT, "edited after update")
        self._atomic_write(path, prev)
        return {"undone": True, "kind": "update", "note_id": meta["note_id"]}

    async def content_hash(self, note_id: str) -> str | None:
        try:
            _p, _r, _m, _b, text = self._locate(note_id)
        except BackendError:
            return None
        return content_hash(text)

    async def read_raw(self, note_id: str) -> str:
        _p, _r, _m, _b, text = self._locate(note_id)
        return text

    def _locate(self, note_id: str):
        root = self.locator.require()
        for path in root.rglob("*.md"):
            if ".obsidian" in path.parts:
                continue
            text = path.read_text(encoding="utf-8")
            try:
                meta, body = split_frontmatter(text)
            except FrontmatterError as exc:
                raise BackendError(exc.code, exc.message) from exc
            if str(meta.get("jarvis_id")) == note_id:
                rel = path.relative_to(root).as_posix()
                return path, rel, meta, body, text
        raise BackendError(MemoryErrorCode.MEMORY_NOTE_NOT_FOUND, note_id)

    def _ref_from_file(self, path: Path, rel: str) -> MemoryNoteRef:
        text = path.read_text(encoding="utf-8")
        meta, _body = split_frontmatter(text)
        return self._ref_from_meta(meta, rel, text)

    def _ref_from_meta(self, meta: dict, rel: str, text: str) -> MemoryNoteRef:
        note_id = str(meta.get("jarvis_id") or f"ext:{rel}")
        sens = str(meta.get("sensitivity") or "normal")
        try:
            sensitivity = MemorySensitivity(sens)
        except ValueError:
            sensitivity = MemorySensitivity.NORMAL
        tags = meta.get("tags") or []
        if isinstance(tags, str):
            tags = [tags]
        return MemoryNoteRef(
            note_id=note_id,
            relative_path=rel,
            note_type=meta.get("type"),
            title=str(meta.get("title") or Path(rel).stem),
            sensitivity=sensitivity,
            created_at=_parse_dt(meta.get("created")),
            updated_at=_parse_dt(meta.get("updated")),
            content_hash=content_hash(text),
            source=str(meta.get("source") or "manual"),
            tags=[str(t) for t in tags],
        )

    def _render_new(
        self,
        *,
        note_id: str,
        title: str,
        note_type: MemoryNoteType | str,
        body: str,
        sensitivity: MemorySensitivity,
        source: MemorySource,
    ) -> str:
        now = utc_now().isoformat()
        meta = {
            "jarvis_id": note_id,
            "type": str(note_type),
            "title": title,
            "created": now,
            "updated": now,
            "source": str(source),
            "sensitivity": str(sensitivity),
            "tags": ["jarvis"],
        }
        return render_document(meta, f"# {title}\n\n{body.strip()}\n")

    async def _write_new(self, rel: str, **kwargs: Any) -> None:
        path = self.locator.resolve_relative(rel)
        text = self._render_new(
            note_id=kwargs["note_id"],
            title=kwargs["title"],
            note_type=kwargs["note_type"],
            body=kwargs["body"],
            sensitivity=MemorySensitivity.NORMAL,
            source=kwargs["source"],
        )
        self._atomic_write(path, text)

    def _atomic_write(self, path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + f".tmp.{os.getpid()}")
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)

    def _record_undo(self, action_id: str, **meta: Any) -> None:
        payload = dict(meta)
        payload["action_id"] = action_id
        self._undo_meta[action_id] = payload
        if self.undo_dir:
            import json

            self.undo_dir.mkdir(parents=True, exist_ok=True)
            serializable = {k: v for k, v in payload.items() if k != "previous_text"}
            (self.undo_dir / f"{action_id}.json").write_text(
                json.dumps(serializable, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            if payload.get("previous_text") is not None:
                (self.undo_dir / f"{action_id}.md").write_text(payload["previous_text"], encoding="utf-8")

    def _save_undo_snapshot(self, action_id: str, rel: str, text: str) -> None:
        if self.undo_dir:
            self.undo_dir.mkdir(parents=True, exist_ok=True)
            (self.undo_dir / f"{action_id}.md").write_text(text, encoding="utf-8")


def _slug(title: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "-", title.strip()).strip("-")
    return (s or "note")[:80]


def _snip(body: str, q: str, n: int) -> str:
    low = body.lower()
    idx = low.find(q)
    if idx < 0:
        return body[:n]
    start = max(0, idx - 40)
    return body[start : start + n].replace("\n", " ")


def _sensitivity_rank(value: MemorySensitivity | str) -> int:
    order = {"normal": 0, "private": 1, "restricted": 2}
    return order.get(str(value), 0)


def _parse_dt(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
