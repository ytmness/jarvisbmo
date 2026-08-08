"""Patch validation and atomic application for Developer Mode."""

from __future__ import annotations

import fnmatch
import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from jarvis_developer_contracts.errors import DeveloperError, DeveloperErrorCode
from jarvis_developer_contracts.models import (
    CreateFileOperation,
    DevelopmentScopeGrant,
    DeveloperProjectManifest,
    ModifyFileOperation,
    PatchProposal,
    PatchResultStatus,
)
from jarvis_developer_contracts.ports import GitBackend
from jarvis_core.memory.secrets import scan_text

HARD_BLOCK_PREFIXES = (
    ".git/",
    ".cursor/",
    "data/runtime/",
)
HARD_BLOCK_PATTERNS = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "credentials*",
)

_HUNK_RE = re.compile(
    r"^@@ -(?P<old_start>\d+)(?:,(?P<old_count>\d+))? "
    r"\+(?P<new_start>\d+)(?:,(?P<new_count>\d+))? @@"
)


@dataclass
class DiffHunk:
    old_start: int
    old_count: int
    new_start: int
    new_count: int
    lines: list[str]
    source_path: str = ""
    target_path: str = ""


@dataclass
class PatchValidationOutcome:
    status: PatchResultStatus
    details: dict[str, Any] = field(default_factory=dict)
    error_code: str | None = None


def normalize_relative_path(path: str) -> str:
    raw = (path or "").strip().replace("\\", "/")
    if not raw:
        raise DeveloperError(DeveloperErrorCode.PATH_ESCAPE, "empty path")
    if raw.startswith("/") or raw.startswith("~"):
        raise DeveloperError(DeveloperErrorCode.PATH_ESCAPE, "absolute posix path denied")
    if re.match(r"^[A-Za-z]:/", raw) or raw.startswith("//"):
        raise DeveloperError(DeveloperErrorCode.PATH_ESCAPE, "absolute windows path denied")
    parts = [p for p in raw.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise DeveloperError(DeveloperErrorCode.PATH_ESCAPE, "path traversal denied")
    if not parts:
        raise DeveloperError(DeveloperErrorCode.PATH_ESCAPE, "empty path")
    return "/".join(parts)


def is_hard_blocked(rel: str) -> bool:
    path = rel.replace("\\", "/")
    lower = path.lower()
    for prefix in HARD_BLOCK_PREFIXES:
        if path.startswith(prefix) or f"/{prefix}" in f"/{path}":
            return True
    name = Path(path).name
    for pattern in HARD_BLOCK_PATTERNS:
        if fnmatch.fnmatch(path, pattern) or fnmatch.fnmatch(name, pattern):
            return True
        if fnmatch.fnmatch(lower, pattern.lower()) or fnmatch.fnmatch(name.lower(), pattern.lower()):
            return True
    if path == ".env" or path.startswith(".env."):
        return True
    return False


def path_in_scopes(rel: str, scopes: list[str]) -> bool:
    if not scopes:
        return False
    path = rel.replace("\\", "/")
    for scope in scopes:
        pattern = scope.replace("\\", "/")
        if fnmatch.fnmatch(path, pattern):
            return True
        # Directory-style scope
        if pattern.endswith("/**") and (
            path == pattern[:-3].rstrip("/") or path.startswith(pattern[:-2])
        ):
            return True
        if pattern.endswith("/") and path.startswith(pattern):
            return True
    return False


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def estimate_diff_lines(proposal: PatchProposal) -> int:
    count = 0
    for op in proposal.operations:
        if isinstance(op, CreateFileOperation):
            count += max(1, len(op.content.splitlines()))
            continue
        for line in op.patch.splitlines():
            if line.startswith("+++") or line.startswith("---"):
                continue
            if line.startswith("+") or line.startswith("-"):
                count += 1
    return count


def parse_unified_diff(patch: str) -> list[DiffHunk]:
    text = patch or ""
    if not text.strip():
        raise DeveloperError(DeveloperErrorCode.PATCH_REJECTED, "empty patch")
    if "GIT binary patch" in text or re.search(r"^Binary files .* differ", text, re.M):
        raise DeveloperError(DeveloperErrorCode.UNSUPPORTED_OPERATION, "binary patches denied")

    lines = text.splitlines()
    hunks: list[DiffHunk] = []
    i = 0
    source_path = ""
    target_path = ""
    saw_hunk = False
    while i < len(lines):
        line = lines[i]
        if line.startswith("--- "):
            source_path = line[4:].strip()
            if source_path.startswith("a/"):
                source_path = source_path[2:]
            i += 1
            continue
        if line.startswith("+++ "):
            target_path = line[4:].strip()
            if target_path.startswith("b/"):
                target_path = target_path[2:]
            i += 1
            continue
        m = _HUNK_RE.match(line)
        if m:
            saw_hunk = True
            old_start = int(m.group("old_start"))
            old_count = int(m.group("old_count") or "1")
            new_start = int(m.group("new_start"))
            new_count = int(m.group("new_count") or "1")
            body: list[str] = []
            i += 1
            while i < len(lines):
                row = lines[i]
                if row.startswith("@@ ") or row.startswith("--- ") or row.startswith("diff "):
                    break
                if row.startswith("\\"):  # "\ No newline at end of file"
                    i += 1
                    continue
                if not row or row[0] not in {" ", "+", "-"}:
                    raise DeveloperError(
                        DeveloperErrorCode.PATCH_REJECTED,
                        f"malformed hunk line: {row!r}",
                    )
                body.append(row)
                i += 1
            hunks.append(
                DiffHunk(
                    old_start=old_start,
                    old_count=old_count,
                    new_start=new_start,
                    new_count=new_count,
                    lines=body,
                    source_path=source_path,
                    target_path=target_path,
                )
            )
            continue
        if line.startswith("diff ") or line.startswith("index ") or not line.strip():
            i += 1
            continue
        # stray content outside headers
        if line[0:1] in {"+", "-", " "} and not saw_hunk:
            raise DeveloperError(DeveloperErrorCode.PATCH_REJECTED, "patch missing hunk headers")
        i += 1

    if not hunks:
        raise DeveloperError(DeveloperErrorCode.PATCH_REJECTED, "no hunks in patch")
    return hunks


def apply_unified_diff(original: str, patch: str) -> str:
    hunks = parse_unified_diff(patch)
    # Normalize to lines without forcing trailing newline semantics wrongly.
    src_lines = original.splitlines(keepends=True)
    # Work with newline-stripped working copy then rejoin with \n
    working = [ln.rstrip("\r\n") for ln in original.splitlines()]
    # If original ended with newline keep track
    ends_with_nl = original.endswith("\n") or original.endswith("\r\n")

    # Apply from bottom to top so line numbers stay valid when possible
    for hunk in sorted(hunks, key=lambda h: h.old_start, reverse=True):
        start = max(0, hunk.old_start - 1)
        old_slice = working[start : start + hunk.old_count]
        expected: list[str] = []
        replacement: list[str] = []
        for row in hunk.lines:
            tag, content = row[0], row[1:]
            if tag == " ":
                expected.append(content)
                replacement.append(content)
            elif tag == "-":
                expected.append(content)
            elif tag == "+":
                replacement.append(content)
        # Context match: prefer exact slice, else search nearby
        if old_slice != expected:
            found = None
            # search whole file for expected block
            if expected:
                for idx in range(0, max(1, len(working) - len(expected) + 1)):
                    if working[idx : idx + len(expected)] == expected:
                        found = idx
                        break
            elif hunk.old_count == 0:
                found = start
            if found is None:
                raise DeveloperError(
                    DeveloperErrorCode.PATCH_APPLY_FAILED,
                    f"hunk context mismatch at line {hunk.old_start}",
                )
            start = found
            old_count = len(expected)
        else:
            old_count = hunk.old_count if expected or hunk.old_count else 0
            if not expected and hunk.old_count == 0:
                old_count = 0
            else:
                old_count = len(expected)
        working[start : start + old_count] = replacement

    text = "\n".join(working)
    if ends_with_nl and (text or src_lines):
        text += "\n"
    elif original == "" and text:
        # new content defaults to trailing newline for text files
        if not text.endswith("\n"):
            text += "\n"
    return text


def _resolve_in_worktree(worktree: Path, rel: str) -> Path:
    root = worktree.resolve()
    candidate = (root / rel).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise DeveloperError(DeveloperErrorCode.PATH_ESCAPE, rel) from exc
    return candidate


class PatchValidator:
    def validate(
        self,
        proposal: PatchProposal,
        grant: DevelopmentScopeGrant,
        worktree: Path,
        manifest: DeveloperProjectManifest,
    ) -> PatchValidationOutcome:
        details: dict[str, Any] = {"proposal_id": proposal.proposal_id}

        if grant.is_expired():
            return PatchValidationOutcome(
                PatchResultStatus.REJECTED,
                details,
                DeveloperErrorCode.APPROVAL_EXPIRED.value,
            )
        if proposal.developer_session_id != grant.session_id:
            return PatchValidationOutcome(
                PatchResultStatus.REJECTED,
                {**details, "reason": "session mismatch"},
                DeveloperErrorCode.GRANT_INVALID.value,
            )
        if proposal.change_plan_id != grant.change_plan_id:
            return PatchValidationOutcome(
                PatchResultStatus.REJECTED,
                {**details, "reason": "change_plan mismatch"},
                DeveloperErrorCode.GRANT_INVALID.value,
            )
        if proposal.base_commit != grant.base_commit:
            return PatchValidationOutcome(
                PatchResultStatus.REJECTED,
                {**details, "reason": "base_commit mismatch"},
                DeveloperErrorCode.GRANT_INVALID.value,
            )

        if len(proposal.operations) > grant.max_files:
            return PatchValidationOutcome(
                PatchResultStatus.REJECTED,
                {**details, "reason": "too many files"},
                DeveloperErrorCode.CHANGESET_TOO_LARGE.value,
            )
        est = estimate_diff_lines(proposal)
        details["estimated_diff_lines"] = est
        if est > grant.max_diff_lines:
            return PatchValidationOutcome(
                PatchResultStatus.REJECTED,
                details,
                DeveloperErrorCode.CHANGESET_TOO_LARGE.value,
            )

        forbidden = list(grant.forbidden_scopes) + list(manifest.forbidden_paths)
        allowed_ext = {e.lower() if e.startswith(".") else f".{e.lower()}" for e in manifest.allowed_source_extensions}

        for op in proposal.operations:
            try:
                rel = normalize_relative_path(op.relative_path)
            except DeveloperError as exc:
                return PatchValidationOutcome(
                    PatchResultStatus.REJECTED,
                    {**details, "path": op.relative_path, "reason": exc.message},
                    DeveloperErrorCode.PATH_ESCAPE.value,
                )
            if is_hard_blocked(rel) or path_in_scopes(rel, forbidden):
                return PatchValidationOutcome(
                    PatchResultStatus.REJECTED,
                    {**details, "path": rel, "reason": "forbidden path"},
                    DeveloperErrorCode.PATCH_REJECTED.value,
                )
            if not path_in_scopes(rel, grant.allowed_path_scopes):
                return PatchValidationOutcome(
                    PatchResultStatus.SCOPE_EXPANSION_REQUIRED,
                    {**details, "path": rel, "reason": "out of allowed scopes"},
                    DeveloperErrorCode.SCOPE_EXPANSION_REQUIRED.value,
                )
            ext = Path(rel).suffix.lower()
            if allowed_ext and ext and ext not in allowed_ext:
                return PatchValidationOutcome(
                    PatchResultStatus.REJECTED,
                    {**details, "path": rel, "reason": f"extension {ext} denied"},
                    DeveloperErrorCode.PATCH_REJECTED.value,
                )

            target = _resolve_in_worktree(worktree, rel)

            if isinstance(op, ModifyFileOperation):
                if op.op not in grant.allowed_operations:
                    return PatchValidationOutcome(
                        PatchResultStatus.REJECTED,
                        details,
                        DeveloperErrorCode.UNSUPPORTED_OPERATION.value,
                    )
                if not target.is_file():
                    return PatchValidationOutcome(
                        PatchResultStatus.SOURCE_CHANGED,
                        {**details, "path": rel, "reason": "missing file"},
                        DeveloperErrorCode.PATCH_SOURCE_CHANGED.value,
                    )
                current = target.read_bytes()
                digest = sha256_bytes(current)
                if digest != op.expected_source_hash:
                    return PatchValidationOutcome(
                        PatchResultStatus.SOURCE_CHANGED,
                        {
                            **details,
                            "path": rel,
                            "expected": op.expected_source_hash,
                            "actual": digest,
                        },
                        DeveloperErrorCode.PATCH_SOURCE_CHANGED.value,
                    )
                try:
                    parse_unified_diff(op.patch)
                    new_text = apply_unified_diff(current.decode("utf-8"), op.patch)
                except DeveloperError as exc:
                    return PatchValidationOutcome(
                        PatchResultStatus.REJECTED,
                        {**details, "path": rel, "reason": exc.message},
                        getattr(exc.code, "value", str(exc.code)),
                    )
                except UnicodeDecodeError:
                    return PatchValidationOutcome(
                        PatchResultStatus.REJECTED,
                        {**details, "path": rel, "reason": "binary file"},
                        DeveloperErrorCode.UNSUPPORTED_OPERATION.value,
                    )
                scan = scan_text(self._added_content_from_patch(op.patch))
                if scan.matched:
                    return PatchValidationOutcome(
                        PatchResultStatus.REJECTED,
                        {**details, "path": rel, "secrets": scan.pattern_types},
                        DeveloperErrorCode.SECRET_DETECTED_IN_CHANGESET.value,
                    )
                scan2 = scan_text(new_text)
                if scan2.matched:
                    return PatchValidationOutcome(
                        PatchResultStatus.REJECTED,
                        {**details, "path": rel, "secrets": scan2.pattern_types},
                        DeveloperErrorCode.SECRET_DETECTED_IN_CHANGESET.value,
                    )
            else:
                if op.op not in grant.allowed_operations:
                    return PatchValidationOutcome(
                        PatchResultStatus.REJECTED,
                        details,
                        DeveloperErrorCode.UNSUPPORTED_OPERATION.value,
                    )
                if op.expected_absent and target.exists():
                    return PatchValidationOutcome(
                        PatchResultStatus.SOURCE_CHANGED,
                        {**details, "path": rel, "reason": "expected absent"},
                        DeveloperErrorCode.PATCH_SOURCE_CHANGED.value,
                    )
                scan = scan_text(op.content)
                if scan.matched:
                    return PatchValidationOutcome(
                        PatchResultStatus.REJECTED,
                        {**details, "path": rel, "secrets": scan.pattern_types},
                        DeveloperErrorCode.SECRET_DETECTED_IN_CHANGESET.value,
                    )

        return PatchValidationOutcome(PatchResultStatus.ACCEPTED, details)

    @staticmethod
    def _added_content_from_patch(patch: str) -> str:
        added: list[str] = []
        for line in patch.splitlines():
            if line.startswith("+") and not line.startswith("+++"):
                added.append(line[1:])
        return "\n".join(added)


class PatchApplier:
    def __init__(self, workspace_service: Any, git: GitBackend) -> None:
        self.workspace_service = workspace_service
        self.git = git
        self._applied: set[str] = set()
        self.validator = PatchValidator()

    def apply(
        self,
        session: Any,
        proposal: PatchProposal,
        grant: DevelopmentScopeGrant,
        worktree: Path,
        *,
        manifest: DeveloperProjectManifest | None = None,
    ) -> dict[str, Any]:
        if proposal.proposal_id in self._applied or proposal.proposal_id in getattr(
            session, "applied_proposal_ids", []
        ):
            return {
                "status": PatchResultStatus.ACCEPTED.value,
                "proposal_id": proposal.proposal_id,
                "idempotent": True,
            }

        man = manifest
        if man is None:
            # Minimal permissive manifest for validation limits when not provided.
            man = DeveloperProjectManifest(project_id=grant.project_id)

        outcome = self.validator.validate(proposal, grant, worktree, man)
        if outcome.status != PatchResultStatus.ACCEPTED:
            return {
                "status": outcome.status.value,
                "proposal_id": proposal.proposal_id,
                "error_code": outcome.error_code,
                "details": outcome.details,
            }

        # Snapshot all targets (content bytes or None if absent)
        snapshots: dict[str, bytes | None] = {}
        applied_paths: list[str] = []
        try:
            for op in proposal.operations:
                rel = normalize_relative_path(op.relative_path)
                target = _resolve_in_worktree(worktree, rel)
                if target.exists():
                    snapshots[rel] = target.read_bytes()
                else:
                    snapshots[rel] = None

            for op in proposal.operations:
                rel = normalize_relative_path(op.relative_path)
                target = _resolve_in_worktree(worktree, rel)
                if isinstance(op, ModifyFileOperation):
                    original = target.read_text(encoding="utf-8")
                    updated = apply_unified_diff(original, op.patch)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(updated, encoding="utf-8", newline="\n")
                else:
                    if op.expected_absent and target.exists():
                        raise DeveloperError(
                            DeveloperErrorCode.PATCH_SOURCE_CHANGED,
                            f"file unexpectedly present: {rel}",
                        )
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(op.content, encoding="utf-8", newline="\n")
                applied_paths.append(rel)

        except Exception as exc:
            # Restore ALL snapshots — never git reset --hard
            for rel, content in snapshots.items():
                target = _resolve_in_worktree(worktree, rel)
                try:
                    if content is None:
                        if target.exists():
                            target.unlink()
                    else:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_bytes(content)
                except OSError:
                    pass
            code = getattr(exc, "code", None)
            return {
                "status": PatchResultStatus.REJECTED.value,
                "proposal_id": proposal.proposal_id,
                "error_code": getattr(code, "value", None)
                or DeveloperErrorCode.PATCH_APPLY_FAILED.value,
                "details": {"message": str(exc), "restored": True},
            }

        self._applied.add(proposal.proposal_id)
        ids = list(getattr(session, "applied_proposal_ids", []) or [])
        if proposal.proposal_id not in ids:
            ids.append(proposal.proposal_id)
            session.applied_proposal_ids = ids

        return {
            "status": PatchResultStatus.ACCEPTED.value,
            "proposal_id": proposal.proposal_id,
            "paths": applied_paths,
            "idempotent": False,
        }
