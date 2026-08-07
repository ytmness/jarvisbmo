from __future__ import annotations

from urllib.parse import quote


class ObsidianUriAdapter:
    """Typed Obsidian URI builder. Never accepts raw URIs from Cursor."""

    def __init__(self, vault_name: str) -> None:
        self.vault_name = vault_name

    def open_vault(self) -> str:
        return f"obsidian://open?vault={quote(self.vault_name)}"

    def open_note(self, relative_path: str) -> str:
        file_path = relative_path.replace("\\", "/")
        return f"obsidian://open?vault={quote(self.vault_name)}&file={quote(file_path)}"

    def open_search(self, query: str) -> str:
        return f"obsidian://search?vault={quote(self.vault_name)}&query={quote(query)}"
