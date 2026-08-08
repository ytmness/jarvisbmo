from __future__ import annotations

from pathlib import Path

from jarvis_developer_contracts.errors import DeveloperError, DeveloperErrorCode


class FakeGitBackend:
    """In-memory Git stub for offline tests."""

    def __init__(self) -> None:
        self.head = "a" * 40
        self.branch = "main"
        self.dirty = False
        self.status_text = ""
        self.diff_text = ""
        self.files: list[str] = []
        self.worktrees: dict[str, dict[str, str]] = {}
        self.denied_calls: list[str] = []
        self.calls: list[list[str]] = []

    def rev_parse(self, repo: Path, ref: str = "HEAD") -> str:
        self.calls.append(["rev-parse", ref])
        return self.head

    def status_porcelain(self, repo: Path) -> str:
        self.calls.append(["status", "--porcelain=v2"])
        return self.status_text or f"# branch.head {self.branch}\n"

    def is_dirty(self, repo: Path) -> bool:
        return self.dirty

    def current_branch(self, repo: Path) -> str:
        return self.branch

    def diff(
        self,
        repo: Path,
        *,
        cached: bool = False,
        check: bool = False,
        paths: list[str] | None = None,
    ) -> str:
        args = ["diff"]
        if check:
            args.append("--check")
        self.calls.append(args)
        return self.diff_text

    def ls_files(self, repo: Path) -> list[str]:
        return list(self.files)

    def hash_object(self, repo: Path, path: Path) -> str:
        return "0" * 40

    def worktree_add(
        self, repo: Path, path: Path, branch: str, *, base_commit: str
    ) -> None:
        path.mkdir(parents=True, exist_ok=True)
        (path / ".git").write_text("gitdir: fake\n", encoding="utf-8")
        self.worktrees[str(path)] = {
            "path": str(path),
            "branch": branch,
            "head": base_commit,
        }
        self.calls.append(["worktree", "add", "-b", branch, str(path), base_commit])

    def worktree_list(self, repo: Path) -> list[dict[str, str]]:
        return list(self.worktrees.values())

    def worktree_remove(self, repo: Path, path: Path, *, force: bool = False) -> None:
        self.worktrees.pop(str(path), None)
        self.calls.append(["worktree", "remove", str(path)])

    def deny(self, op: str) -> None:
        self.denied_calls.append(op)
        raise DeveloperError(
            DeveloperErrorCode.GIT_OPERATION_DENIED,
            f"git {op} is denied in Phase 7",
        )
