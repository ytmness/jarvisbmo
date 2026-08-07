"""Graphify integration — Phase 1 stub. Not a runtime dependency."""

from typing import Protocol


class GraphifyPort(Protocol):
    async def query(self, repo_id: str, query: str) -> dict: ...


class NotImplementedGraphify:
    async def query(self, repo_id: str, query: str) -> dict:
        raise NotImplementedError("Graphify runtime integration is not implemented in Phase 1")
