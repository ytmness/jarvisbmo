from __future__ import annotations

from pathlib import Path

from jarvis_graph_contracts.errors import GraphError, GraphErrorCode
from jarvis_graph_contracts.models import GraphContextPack, GraphSourceRef, SourceContext
from jarvis_core.code_graph.projects import ProjectConfig
from jarvis_core.memory.secrets import scan_text

_ALLOWED_EXT = {".py", ".ts", ".tsx", ".js", ".jsx", ".toml", ".md", ".json", ".yaml", ".yml"}
_DENIED_NAMES = {".env", ".env.local", ".env.production", "id_rsa", "id_ed25519", "credentials.json"}


class SourceSnippetService:
    def __init__(
        self,
        *,
        max_files: int = 6,
        max_chars_per_file: int = 2500,
        max_total_chars: int = 8000,
    ) -> None:
        self.max_files = max_files
        self.max_chars_per_file = max_chars_per_file
        self.max_total_chars = max_total_chars

    def release(
        self,
        project: ProjectConfig,
        pack: GraphContextPack,
        *,
        refs: list[GraphSourceRef] | None = None,
    ) -> list[SourceContext]:
        selected = refs if refs is not None else pack.source_references
        out: list[SourceContext] = []
        total = 0
        root = project.repo_root.resolve()
        for ref in selected[: self.max_files]:
            if not ref.path:
                continue
            rel = Path(ref.path)
            if rel.is_absolute() or ".." in rel.parts:
                raise GraphError(GraphErrorCode.PATH_ESCAPE, ref.path)
            candidate = (root / rel).resolve()
            try:
                candidate.relative_to(root)
            except ValueError as exc:
                raise GraphError(GraphErrorCode.PATH_ESCAPE, ref.path) from exc
            if any(part == ".git" for part in candidate.parts):
                raise GraphError(GraphErrorCode.SOURCE_DENIED, ".git denied")
            if candidate.name in _DENIED_NAMES or candidate.suffix.lower() == ".env":
                raise GraphError(GraphErrorCode.SOURCE_DENIED, "sensitive file denied")
            if candidate.suffix.lower() not in _ALLOWED_EXT:
                raise GraphError(GraphErrorCode.SOURCE_DENIED, f"extension denied: {candidate.suffix}")
            if not candidate.is_file():
                continue
            # Reject binary-ish
            raw = candidate.read_bytes()
            if b"\x00" in raw[:2048]:
                raise GraphError(GraphErrorCode.SOURCE_DENIED, "binary denied")
            text = raw.decode("utf-8", errors="replace")
            lines = text.splitlines()
            start = max(1, int(ref.start_line or 1))
            end = min(len(lines), int(ref.end_line or (start + 40)))
            if end < start:
                end = start
            snippet = "\n".join(lines[start - 1 : end])
            if len(snippet) > self.max_chars_per_file:
                snippet = snippet[: self.max_chars_per_file]
            findings = scan_text(snippet)
            redacted = False
            if findings.matched:
                snippet = "[REDACTED: secret scanner hit]"
                redacted = True
            if total + len(snippet) > self.max_total_chars:
                break
            total += len(snippet)
            out.append(
                SourceContext(
                    project_id=project.project_id,
                    path=rel.as_posix(),
                    start_line=start,
                    end_line=end,
                    text=snippet,
                    redacted=redacted,
                    chars=len(snippet),
                )
            )
        return out
