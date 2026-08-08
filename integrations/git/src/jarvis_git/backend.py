from __future__ import annotations

import subprocess
from pathlib import Path

from jarvis_developer_contracts.errors import DeveloperError, DeveloperErrorCode

DENIED_TOP_LEVEL = frozenset(
    {
        "push",
        "pull",
        "fetch",
        "merge",
        "rebase",
        "cherry-pick",
        "tag",
        "commit",
        "stash",
        "reset",
        "clean",
        "remote",
        "clone",
        "am",
        "apply",
        "checkout",
        "switch",
        "config",
    }
)


class GitCommandBackend:
    """Typed Git backend. Never shell=True. Deny-list enforced before argv."""

    def __init__(self, git_executable: str = "git") -> None:
        self.git_executable = git_executable

    def _run(self, repo: Path, args: list[str], *, check: bool = True) -> str:
        if not args:
            raise DeveloperError(DeveloperErrorCode.GIT_OPERATION_DENIED, "empty git argv")
        top = args[0]
        if top in DENIED_TOP_LEVEL:
            raise DeveloperError(
                DeveloperErrorCode.GIT_OPERATION_DENIED,
                f"git {top} is denied in Phase 7",
            )
        if top == "worktree" and len(args) > 1 and args[1] not in {"add", "list", "remove", "prune"}:
            raise DeveloperError(
                DeveloperErrorCode.GIT_OPERATION_DENIED,
                f"git worktree {args[1]} denied",
            )
        proc = subprocess.run(
            [self.git_executable, *args],
            cwd=str(repo),
            capture_output=True,
            text=True,
            shell=False,
            check=False,
            timeout=60,
        )
        if check and proc.returncode != 0:
            raise DeveloperError(
                DeveloperErrorCode.INTERNAL_ERROR,
                f"git {' '.join(args)} failed: {proc.stderr.strip()}",
            )
        return proc.stdout

    def rev_parse(self, repo: Path, ref: str = "HEAD") -> str:
        return self._run(repo, ["rev-parse", ref]).strip()

    def status_porcelain(self, repo: Path) -> str:
        return self._run(repo, ["status", "--porcelain=v2", "--branch"])

    def is_dirty(self, repo: Path) -> bool:
        out = self._run(repo, ["status", "--porcelain"])
        return bool(out.strip())

    def current_branch(self, repo: Path) -> str:
        return self._run(repo, ["rev-parse", "--abbrev-ref", "HEAD"]).strip()

    def diff(
        self,
        repo: Path,
        *,
        cached: bool = False,
        check: bool = False,
        paths: list[str] | None = None,
    ) -> str:
        args = ["diff"]
        if cached:
            args.append("--cached")
        if check:
            args.append("--check")
        if paths:
            args.append("--")
            args.extend(paths)
        return self._run(repo, args, check=False)

    def ls_files(self, repo: Path) -> list[str]:
        out = self._run(repo, ["ls-files"])
        return [line for line in out.splitlines() if line.strip()]

    def hash_object(self, repo: Path, path: Path) -> str:
        return self._run(repo, ["hash-object", str(path)]).strip()

    def worktree_add(
        self, repo: Path, path: Path, branch: str, *, base_commit: str
    ) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._run(
            repo,
            ["worktree", "add", "-b", branch, str(path), base_commit],
        )

    def worktree_list(self, repo: Path) -> list[dict[str, str]]:
        out = self._run(repo, ["worktree", "list", "--porcelain"])
        entries: list[dict[str, str]] = []
        current: dict[str, str] = {}
        for line in out.splitlines():
            if not line.strip():
                if current:
                    entries.append(current)
                    current = {}
                continue
            if line.startswith("worktree "):
                current["path"] = line.split(" ", 1)[1]
            elif line.startswith("HEAD "):
                current["head"] = line.split(" ", 1)[1]
            elif line.startswith("branch "):
                current["branch"] = line.split(" ", 1)[1]
        if current:
            entries.append(current)
        return entries

    def worktree_remove(self, repo: Path, path: Path, *, force: bool = False) -> None:
        args = ["worktree", "remove"]
        if force:
            args.append("--force")
        args.append(str(path))
        self._run(repo, args)
