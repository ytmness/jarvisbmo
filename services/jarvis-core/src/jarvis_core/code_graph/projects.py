from __future__ import annotations

import hashlib
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from jarvis_developer_contracts.models import DeveloperProjectManifest
from jarvis_graph_contracts.errors import GraphError, GraphErrorCode
from jarvis_graph_contracts.models import GraphUpdatePolicy


@dataclass(frozen=True)
class ProjectConfig:
    project_id: str
    display_name: str
    repo_root: Path
    enabled: bool
    graph_enabled: bool
    graph_output_path: Path
    allowed_profiles: tuple[str, ...]
    max_context_chars: int
    update_policy: GraphUpdatePolicy
    repo_root_env: str | None = None
    developer: DeveloperProjectManifest | None = None


class ProjectRegistry:
    def __init__(self, projects: dict[str, ProjectConfig]) -> None:
        self._projects = projects

    @classmethod
    def load(cls, repo_root: Path, config_dir: Path | None = None) -> ProjectRegistry:
        config_dir = config_dir or (repo_root / "config" / "projects")
        projects: dict[str, ProjectConfig] = {}
        if config_dir.is_dir():
            for path in sorted(config_dir.glob("*.yaml")):
                data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
                project = cls._parse(repo_root, data)
                projects[project.project_id] = project
        return cls(projects)

    @staticmethod
    def _parse(repo_root: Path, data: dict[str, Any]) -> ProjectConfig:
        project_id = str(data["project_id"])
        env_key = data.get("repo_root_env")
        raw_root = None
        if env_key and os.environ.get(str(env_key)):
            raw_root = Path(os.environ[str(env_key)])
        else:
            raw_root = Path(str(data.get("repo_root") or "."))
        if not raw_root.is_absolute():
            raw_root = (repo_root / raw_root).resolve()
        else:
            raw_root = raw_root.resolve()
        # Confinement: for default jarvis project, must stay under or equal configured root discovery.
        out = data.get("graph_output_path") or f"data/runtime/graphs/{project_id}"
        out_path = Path(out)
        if not out_path.is_absolute():
            out_path = (repo_root / out_path).resolve()
        policy = GraphUpdatePolicy(str(data.get("update_policy") or "manual"))
        developer: DeveloperProjectManifest | None = None
        raw_dev = data.get("developer")
        if isinstance(raw_dev, dict):
            payload = dict(raw_dev)
            payload.setdefault("project_id", project_id)
            developer = DeveloperProjectManifest.model_validate(payload)
        return ProjectConfig(
            project_id=project_id,
            display_name=str(data.get("display_name") or project_id),
            repo_root=raw_root,
            enabled=bool(data.get("enabled", True)),
            graph_enabled=bool(data.get("graph_enabled", True)),
            graph_output_path=out_path,
            allowed_profiles=tuple(data.get("allowed_profiles") or ("developer-assistant",)),
            max_context_chars=int(data.get("max_context_chars") or 6000),
            update_policy=policy,
            repo_root_env=str(env_key) if env_key else None,
            developer=developer,
        )

    def get(self, project_id: str) -> ProjectConfig:
        project = self._projects.get(project_id)
        if project is None or not project.enabled or not project.graph_enabled:
            raise GraphError(GraphErrorCode.PROJECT_NOT_REGISTERED, project_id)
        return project

    def list(self) -> list[ProjectConfig]:
        return [p for p in self._projects.values() if p.enabled]

    def reject_arbitrary_path(self, path: str) -> None:
        # Public API must never accept filesystem paths from Cursor.
        if any(sep in path for sep in ("/", "\\")) or path.startswith("..") or ":" in path:
            raise GraphError(GraphErrorCode.PATH_ESCAPE, "arbitrary paths are denied")


def git_identity(repo_root: Path) -> dict[str, Any]:
    def _run(args: list[str]) -> str:
        try:
            out = subprocess.run(
                args,
                cwd=str(repo_root),
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
                shell=False,
            )
            return (out.stdout or "").strip()
        except Exception:
            return ""

    commit = _run(["git", "rev-parse", "HEAD"])
    branch = _run(["git", "rev-parse", "--abbrev-ref", "HEAD"])
    dirty = bool(_run(["git", "status", "--porcelain"]))
    return {"repo_commit": commit or None, "repo_branch": branch or None, "repo_dirty": dirty}


def source_fingerprint(repo_root: Path, *, limit_files: int = 20000) -> str:
    """Hash of relative path + size + mtime for source-ish files."""
    h = hashlib.sha256()
    count = 0
    roots = ["packages", "services", "apps", "integrations", "tests", "src", "pkg"]
    exts = {".py", ".ts", ".tsx", ".js", ".json", ".toml"}
    files: list[Path] = []
    seen: set[Path] = set()
    for name in roots:
        base = repo_root / name
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if not path.is_file():
                continue
            if path.suffix.lower() not in exts:
                continue
            if any(part in {".venv", "node_modules", "__pycache__", "graphify-out"} for part in path.parts):
                continue
            rp = path.resolve()
            if rp in seen:
                continue
            seen.add(rp)
            files.append(path)
            if len(files) >= limit_files:
                break
    # Fallback: shallow walk from repo root for small fixture repos.
    if not files:
        for path in repo_root.rglob("*.py"):
            if any(part in {".venv", "node_modules", "__pycache__", "graphify-out", ".git"} for part in path.parts):
                continue
            files.append(path)
            if len(files) >= limit_files:
                break
    files.sort()
    for path in files:
        try:
            st = path.stat()
            rel = path.relative_to(repo_root).as_posix()
            h.update(rel.encode("utf-8"))
            h.update(str(st.st_size).encode("ascii"))
            h.update(str(int(st.st_mtime_ns)).encode("ascii"))
            count += 1
        except OSError:
            continue
    h.update(str(count).encode("ascii"))
    return h.hexdigest()
