"""Learning security primitives — reserved phrases, authority, path confinement."""

from __future__ import annotations

import os
from pathlib import Path

from jarvis_core.learning.contracts import LearningAuthority, LearningLimits


RESERVED_PHRASES = frozenset(
    {
        "detente",
        "para",
        "basta",
        "stop",
        "callate",
        "cállate",
        "silencio",
        "duerme",
        "duermete",
        "duérmete",
        "cancela",
        "cancelar",
        "confirmo",
        "confirm",
        "niego",
        "deny",
        "no confirmes",
        "gracias jarvis",
        "puedes dormir",
        "eso es todo",
        "descansa",
        "ya no te necesito",
        "cierra la conversacion",
        "cierra la conversación",
        "cerrar conversacion",
        "cerrar conversación",
    }
)


class ReservedPhraseRegistry:
    """Built-in safety intents that learned triggers must never shadow."""

    def __init__(self, extra: set[str] | None = None) -> None:
        self._phrases = {self.normalize(p) for p in RESERVED_PHRASES}
        if extra:
            self._phrases |= {self.normalize(p) for p in extra}

    @staticmethod
    def normalize(text: str) -> str:
        return " ".join((text or "").strip().lower().split())

    def is_reserved(self, phrase: str) -> bool:
        n = self.normalize(phrase)
        if not n:
            return False
        if n in self._phrases:
            return True
        # Exact token match against single-word reserved
        tokens = set(n.split())
        return bool(tokens & self._phrases)

    def colliding(self, phrases: list[str]) -> list[str]:
        return [p for p in phrases if self.is_reserved(p)]


def assert_local_user_authority(authority: LearningAuthority | str | None) -> None:
    if authority != LearningAuthority.LOCAL_USER_EXPLICIT and str(authority) != LearningAuthority.LOCAL_USER_EXPLICIT:
        raise PermissionError("persistent learning requires LOCAL_USER_EXPLICIT authority")


def confine_path(path: Path, root: Path) -> Path:
    """Resolve path and ensure it stays under root. Rejects symlinks/junctions."""
    root_resolved = root.resolve()
    candidate = Path(path)
    if candidate.exists() and (candidate.is_symlink() or _is_junction(candidate)):
        raise ValueError(f"symlink/junction rejected: {candidate}")
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise ValueError(f"path escapes root: {resolved}") from exc
    # Reject parent symlink components
    for parent in [resolved, *resolved.parents]:
        if parent == root_resolved:
            break
        if parent.exists() and (parent.is_symlink() or _is_junction(parent)):
            raise ValueError(f"symlink/junction in path: {parent}")
    return resolved


def _is_junction(path: Path) -> bool:
    try:
        return bool(path.exists() and os.path.islink(path))
    except OSError:
        return False


DEFAULT_LIMITS = LearningLimits()
