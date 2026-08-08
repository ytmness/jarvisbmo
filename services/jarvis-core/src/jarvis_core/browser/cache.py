from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

T = TypeVar("T")


@dataclass
class CacheEntry(Generic[T]):
    key: str
    value: T
    retrieved_at: float
    ttl_seconds: float

    def age_seconds(self, *, now: float | None = None) -> float:
        return (now if now is not None else time.time()) - self.retrieved_at

    def is_fresh(self, *, now: float | None = None) -> bool:
        return self.age_seconds(now=now) <= self.ttl_seconds


@dataclass
class TtlCache(Generic[T]):
    default_ttl_seconds: float
    max_entries: int = 64
    _entries: dict[str, CacheEntry[T]] = field(default_factory=dict)

    def get(
        self,
        key: str,
        *,
        freshness_required: bool = False,
        now: float | None = None,
    ) -> CacheEntry[T] | None:
        entry = self._entries.get(key)
        if entry is None:
            return None
        ts = now if now is not None else time.time()
        if freshness_required and not entry.is_fresh(now=ts):
            return None
        if not entry.is_fresh(now=ts):
            return None
        return entry

    def put(self, key: str, value: T, *, ttl_seconds: float | None = None) -> CacheEntry[T]:
        entry = CacheEntry(
            key=key,
            value=value,
            retrieved_at=time.time(),
            ttl_seconds=float(ttl_seconds if ttl_seconds is not None else self.default_ttl_seconds),
        )
        self._entries[key] = entry
        if len(self._entries) > self.max_entries:
            oldest = min(self._entries.values(), key=lambda e: e.retrieved_at)
            self._entries.pop(oldest.key, None)
        return entry

    def invalidate(self, key: str) -> None:
        self._entries.pop(key, None)

    def clear(self) -> None:
        self._entries.clear()


class PageCache(TtlCache[Any]):
    """Page document cache — default TTL 10 minutes."""

    def __init__(self, *, ttl_seconds: float = 600.0, max_entries: int = 32) -> None:
        super().__init__(default_ttl_seconds=ttl_seconds, max_entries=max_entries)

    @staticmethod
    def make_key(url: str) -> str:
        return hashlib.sha256((url or "").encode("utf-8")).hexdigest()


class SearchResultCache(TtlCache[Any]):
    """Search results cache — default TTL 20 min; freshest mode 3 min."""

    FRESH_TTL_SECONDS = 180.0
    DEFAULT_TTL_SECONDS = 1200.0

    def __init__(self, *, ttl_seconds: float | None = None, max_entries: int = 64) -> None:
        super().__init__(
            default_ttl_seconds=float(
                ttl_seconds if ttl_seconds is not None else self.DEFAULT_TTL_SECONDS
            ),
            max_entries=max_entries,
        )

    @staticmethod
    def make_key(query: str, provider: str) -> str:
        q = " ".join((query or "").lower().split())
        raw = f"{provider}|{q}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def put_results(
        self,
        query: str,
        provider: str,
        value: Any,
        *,
        freshness_required: bool = False,
    ) -> CacheEntry[Any]:
        ttl = self.FRESH_TTL_SECONDS if freshness_required else self.default_ttl_seconds
        return self.put(self.make_key(query, provider), value, ttl_seconds=ttl)
