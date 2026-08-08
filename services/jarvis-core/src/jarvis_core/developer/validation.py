"""ChangeSet analysis and validation pipeline for Developer Mode."""

from __future__ import annotations

import fnmatch
import hashlib
import re
from pathlib import Path
from typing import Any

from jarvis_developer_contracts.errors import DeveloperError, DeveloperErrorCode
from jarvis_developer_contracts.models import (
    ChangeSet,
    DeveloperProjectManifest,
    DevelopmentScopeGrant,
    ValidationResult,
    WorkspaceFileMeta,
    WorkspaceSnapshot,
)
from jarvis_developer_contracts.ports import CommandRunner, GitBackend
from jarvis_core.developer.patching import is_hard_blocked, normalize_relative_path, path_in_scopes
from jarvis_core.memory.secrets import scan_text


def detect_out_of_scope_mutation(
    before: WorkspaceSnapshot,
    after: WorkspaceSnapshot,
    grant: DevelopmentScopeGrant,
) -> list[str]:
    """Return relative paths that mutated outside grant.allowed_path_scopes."""
    before_map = {m.relative_path: m.sha256 for m in before.tracked}
    after_map = {m.relative_path: m.sha256 for m in after.tracked}
    before_untracked = set(before.untracked)
    after_untracked = set(after.untracked)

    changed: set[str] = set()
    for path, digest in after_map.items():
        if before_map.get(path) != digest:
            changed.add(path)
    for path in before_map:
        if path not in after_map:
            changed.add(path)
    changed |= after_untracked - before_untracked
    changed |= before_untracked - after_untracked

    violations: list[str] = []
    for path in sorted(changed):
        try:
            rel = normalize_relative_path(path)
        except DeveloperError:
            violations.append(path)
            continue
        if not path_in_scopes(rel, grant.allowed_path_scopes) or is_hard_blocked(rel):
            violations.append(rel)
    return violations


class ChangeSetAnalyzer:
    def analyze(
        self,
        worktree: Path,
        git: GitBackend,
        grant: DevelopmentScopeGrant,
        manifest: DeveloperProjectManifest,
    ) -> ChangeSet:
        root = Path(worktree)
        status = git.status_porcelain(root)
        diff_text = git.diff(root) or ""

        added: list[str] = []
        modified: list[str] = []
        deleted: list[str] = []
        renamed: list[str] = []
        untracked: list[str] = []

        for line in status.splitlines():
            if not line or line.startswith("#"):
                continue
            # porcelain v2
            if line.startswith("1 ") or line.startswith("u "):
                parts = line.split(" ", 8)
                path = parts[-1] if parts else ""
                xy = parts[1] if len(parts) > 1 else ".."
                path = path.replace("\\", "/")
                if "A" in xy or xy.endswith("A"):
                    added.append(path)
                elif "D" in xy:
                    deleted.append(path)
                else:
                    modified.append(path)
                continue
            if line.startswith("2 "):
                # rename: ... path\torig
                rest = line.split(" ", 9)[-1]
                path = rest.split("\t", 1)[0].replace("\\", "/")
                renamed.append(path)
                continue
            if line.startswith("? "):
                untracked.append(line[2:].strip().replace("\\", "/"))
                continue
            # porcelain v1 fallback: XY path
            if len(line) >= 4 and line[2] == " ":
                xy = line[:2]
                path = line[3:].strip().replace("\\", "/")
                if "->" in path:
                    path = path.split("->", 1)[-1].strip()
                    renamed.append(path)
                elif xy.strip() == "??":
                    untracked.append(path)
                elif "A" in xy:
                    added.append(path)
                elif "D" in xy:
                    deleted.append(path)
                else:
                    modified.append(path)

        # Also parse paths from diff headers
        for m in re.finditer(r"^\+\+\+ b/(.+)$", diff_text, re.M):
            p = m.group(1).replace("\\", "/")
            if p not in added and p not in modified and p not in renamed:
                modified.append(p)

        changed = sorted(set(added + modified + deleted + renamed + untracked))
        lines_added = 0
        lines_removed = 0
        binary_changes: list[str] = []
        for line in diff_text.splitlines():
            if line.startswith("Binary files ") or line.startswith("GIT binary patch"):
                binary_changes.append(line)
                continue
            if line.startswith("+++") or line.startswith("---"):
                continue
            if line.startswith("+"):
                lines_added += 1
            elif line.startswith("-"):
                lines_removed += 1

        scope_violations: list[str] = []
        sensitive: list[str] = []
        generated: list[str] = []
        forbidden = list(grant.forbidden_scopes) + list(manifest.forbidden_paths)
        for path in changed:
            try:
                rel = normalize_relative_path(path)
            except DeveloperError:
                scope_violations.append(path)
                continue
            if is_hard_blocked(rel) or path_in_scopes(rel, forbidden):
                sensitive.append(rel)
            if not path_in_scopes(rel, grant.allowed_path_scopes):
                scope_violations.append(rel)
            for gen in manifest.generated_paths:
                if fnmatch.fnmatch(rel, gen.replace("\\", "/")):
                    generated.append(rel)

        diff_hash = hashlib.sha256(diff_text.encode("utf-8")).hexdigest()
        return ChangeSet(
            changed_files=changed,
            added=sorted(set(added + untracked)),
            modified=sorted(set(modified)),
            deleted=sorted(set(deleted)),
            renamed=sorted(set(renamed)),
            lines_added=lines_added,
            lines_removed=lines_removed,
            binary_changes=binary_changes,
            diff_hash=diff_hash,
            scope_violations=sorted(set(scope_violations)),
            sensitive_files=sorted(set(sensitive)),
            generated_files=sorted(set(generated)),
        )


class ValidationPipeline:
    def __init__(self, commands: CommandRunner) -> None:
        self.commands = commands
        self.analyzer = ChangeSetAnalyzer()

    async def run(
        self,
        worktree: Path,
        git: GitBackend,
        grant: DevelopmentScopeGrant,
        manifest: DeveloperProjectManifest,
        *,
        command_ids: list[str] | None = None,
    ) -> tuple[ChangeSet, list[ValidationResult]]:
        results: list[ValidationResult] = []
        changeset = self.analyzer.analyze(worktree, git, grant, manifest)

        # Size limits
        if (
            len(changeset.changed_files) > grant.max_files
            or (changeset.lines_added + changeset.lines_removed) > grant.max_diff_lines
            or len(changeset.changed_files) > manifest.max_changed_files
            or (changeset.lines_added + changeset.lines_removed) > manifest.max_diff_lines
        ):
            results.append(
                ValidationResult(
                    step="changeset_size",
                    passed=False,
                    summary=DeveloperErrorCode.CHANGESET_TOO_LARGE.value,
                    details={
                        "changed_files": len(changeset.changed_files),
                        "diff_lines": changeset.lines_added + changeset.lines_removed,
                    },
                )
            )
            return changeset, results

        # Scope
        scope_ok = not changeset.scope_violations and not changeset.sensitive_files
        results.append(
            ValidationResult(
                step="scope",
                passed=scope_ok,
                summary="ok" if scope_ok else DeveloperErrorCode.OUT_OF_SCOPE_MUTATION.value,
                details={
                    "violations": changeset.scope_violations,
                    "sensitive": changeset.sensitive_files,
                },
            )
        )

        # Secret scan on changed files
        secret_hits: list[str] = []
        root = Path(worktree)
        for rel in changeset.changed_files:
            if rel in changeset.deleted:
                continue
            try:
                path = (root / rel).resolve()
                path.relative_to(root.resolve())
            except (OSError, ValueError):
                continue
            if not path.is_file():
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            scan = scan_text(text)
            if scan.matched:
                secret_hits.append(rel)
        secrets_ok = not secret_hits
        results.append(
            ValidationResult(
                step="secret_scan",
                passed=secrets_ok,
                summary="ok" if secrets_ok else DeveloperErrorCode.SECRET_DETECTED_IN_CHANGESET.value,
                details={"paths": secret_hits},
            )
        )

        # git diff --check
        check_out = git.diff(root, check=True) or ""
        # --check emits conflict/whitespace errors to stdout when issues found
        check_ok = True
        if "conflict" in check_out.lower() or "trailing whitespace" in check_out.lower():
            # informational; treat explicit error markers as failure when non-empty with markers
            check_ok = "<<<<" not in check_out and ">>>>" not in check_out
        results.append(
            ValidationResult(
                step="git_diff_check",
                passed=check_ok,
                summary="ok" if check_ok else "diff --check reported issues",
                details={"output_chars": len(check_out)},
            )
        )

        ids = list(command_ids if command_ids is not None else grant.allowed_command_ids)
        for cid in ids:
            try:
                out = await self.commands.run(cid, cwd=root)
                results.append(
                    ValidationResult(
                        step=f"command:{cid}",
                        passed=bool(out.get("passed")),
                        exit_code=out.get("exit_code"),
                        summary=(out.get("stderr") or out.get("stdout") or "")[:500],
                        command_id=cid,
                        duration_ms=int(out.get("duration_ms") or 0),
                        details={"argv": out.get("argv")},
                    )
                )
            except DeveloperError as exc:
                results.append(
                    ValidationResult(
                        step=f"command:{cid}",
                        passed=False,
                        summary=exc.message,
                        command_id=cid,
                        details={"error_code": exc.code.value},
                    )
                )

        return changeset, results


def snapshot_workspace(worktree: Path, git: GitBackend, base_commit: str) -> WorkspaceSnapshot:
    root = Path(worktree)
    tracked: list[WorkspaceFileMeta] = []
    for rel in git.ls_files(root):
        path = root / rel
        digest = None
        size = 0
        is_link = False
        try:
            is_link = path.is_symlink()
            if path.is_file():
                data = path.read_bytes()
                digest = hashlib.sha256(data).hexdigest()
                size = len(data)
        except OSError:
            pass
        tracked.append(
            WorkspaceFileMeta(
                relative_path=rel.replace("\\", "/"),
                sha256=digest,
                size=size,
                is_symlink=is_link,
            )
        )
    untracked: list[str] = []
    for line in (git.status_porcelain(root) or "").splitlines():
        if line.startswith("? "):
            untracked.append(line[2:].strip().replace("\\", "/"))
        elif len(line) >= 4 and line[:2].strip() == "??":
            untracked.append(line[3:].strip().replace("\\", "/"))
    return WorkspaceSnapshot(
        base_commit=base_commit,
        tracked=tracked,
        untracked=untracked,
    )
