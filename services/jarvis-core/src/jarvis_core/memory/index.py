from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from jarvis_memory_contracts.models import MemoryNoteRef, MemorySearchQuery, MemorySearchResult, MemorySensitivity


class MemoryIndex:
    """Derived FTS5 index — never source of truth."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS notes_meta (
              note_id TEXT PRIMARY KEY,
              relative_path TEXT NOT NULL,
              title TEXT,
              note_type TEXT,
              sensitivity TEXT,
              content_hash TEXT,
              tags TEXT,
              updated_at TEXT
            )
            """
        )
        self._conn.execute(
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(
              note_id UNINDEXED,
              title,
              tags,
              body,
              relative_path
            )
            """
        )
        self._conn.commit()

    def rebuild(self, rows: list[dict[str, Any]]) -> dict[str, Any]:
        self._conn.execute("DELETE FROM notes_meta")
        self._conn.execute("DELETE FROM notes_fts")
        for row in rows:
            self._conn.execute(
                """
                INSERT INTO notes_meta(note_id, relative_path, title, note_type, sensitivity, content_hash, tags, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row["note_id"],
                    row["relative_path"],
                    row.get("title") or "",
                    row.get("note_type"),
                    row.get("sensitivity") or "normal",
                    row.get("content_hash") or "",
                    ",".join(row.get("tags") or []),
                    row.get("updated_at"),
                ),
            )
            self._conn.execute(
                "INSERT INTO notes_fts(note_id, title, tags, body, relative_path) VALUES (?, ?, ?, ?, ?)",
                (
                    row["note_id"],
                    row.get("title") or "",
                    " ".join(row.get("tags") or []),
                    row.get("body") or "",
                    row["relative_path"],
                ),
            )
        self._conn.commit()
        return {"indexed": len(rows), "path": str(self.db_path)}

    def status(self) -> dict[str, Any]:
        count = self._conn.execute("SELECT COUNT(*) AS c FROM notes_meta").fetchone()["c"]
        return {"notes": count, "path": str(self.db_path), "exists": self.db_path.exists()}

    def search(self, query: MemorySearchQuery, notes_by_id: dict[str, MemoryNoteRef]) -> list[MemorySearchResult]:
        q = query.query.replace('"', " ")
        try:
            rows = self._conn.execute(
                """
                SELECT note_id, title, relative_path, snippet(notes_fts, 3, '', '', '…', 12) AS snip
                FROM notes_fts WHERE notes_fts MATCH ?
                LIMIT ?
                """,
                (q, query.max_results * 3),
            ).fetchall()
        except sqlite3.OperationalError:
            rows = []
        results: list[MemorySearchResult] = []
        ceiling = _rank(query.sensitivity_ceiling)
        for row in rows:
            ref = notes_by_id.get(row["note_id"])
            if ref is None:
                continue
            if _rank(ref.sensitivity) > ceiling:
                if ref.sensitivity == MemorySensitivity.RESTRICTED:
                    continue
                continue
            if ref.sensitivity == MemorySensitivity.RESTRICTED:
                continue
            title_hit = q.lower() in (ref.title or "").lower()
            results.append(
                MemorySearchResult(
                    note=ref,
                    heading=ref.title,
                    snippet=(row["snip"] or "")[: query.max_snippet_chars],
                    relevance=1.0 if title_hit else 0.7,
                    match_type="title" if title_hit else "fulltext",
                    source_path=ref.relative_path,
                    content_hash=ref.content_hash,
                )
            )
            if len(results) >= query.max_results:
                break
        results.sort(key=lambda r: (-r.relevance, r.note.note_id))
        return results


def _rank(value: MemorySensitivity | str) -> int:
    return {"normal": 0, "private": 1, "restricted": 2}.get(str(value), 0)
