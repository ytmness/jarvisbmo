"""Segment speakable text into TTS-friendly sentence chunks."""

from __future__ import annotations

import re

_SENTENCE_SPLIT = re.compile(
    r"(?<=[.!?…])\s+|(?<=[.!?…])(?=[A-ZÁÉÍÓÚÑ¿¡])|(?<=\?)\s+|(?<=¡)|(?<=¿)"
)
_MIN_CHUNK = 12
_MAX_CHUNK = 280


def split_sentences(text: str) -> list[str]:
    cleaned = " ".join((text or "").split()).strip()
    if not cleaned:
        return []
    parts = [p.strip() for p in _SENTENCE_SPLIT.split(cleaned) if p and p.strip()]
    if not parts:
        return [cleaned]
    return parts


def merge_tiny_chunks(parts: list[str], *, min_chars: int = _MIN_CHUNK, max_chars: int = _MAX_CHUNK) -> list[str]:
    """Pack sentences into TTS jobs.

    - Prefer sentence boundaries from ``parts``.
    - Fill each job up to ``max_chars`` so we do not spawn dozens of Speak() calls.
    - Never leave a dangling buffer shorter than ``min_chars`` if another sentence
      can still fit (except for the final leftover).
    """
    if not parts:
        return []
    out: list[str] = []
    buf = ""
    for part in parts:
        if not buf:
            buf = part
            continue
        candidate = f"{buf} {part}".strip()
        if len(candidate) <= max_chars:
            buf = candidate
        else:
            out.append(buf)
            buf = part
    if buf:
        out.append(buf)
    # Second pass: if the last chunk is tiny and previous can absorb it, merge back.
    if len(out) >= 2 and len(out[-1]) < min_chars:
        merged = f"{out[-2]} {out[-1]}".strip()
        if len(merged) <= max_chars:
            out[-2] = merged
            out.pop()
    return out


class SpeechFormatter:
    """Formats assistant text for speech: sentence segmentation + optional style."""

    def __init__(self, *, min_chars: int = _MIN_CHUNK, max_chars: int = _MAX_CHUNK) -> None:
        self.min_chars = min_chars
        self.max_chars = max_chars
        self._buffer = ""

    def reset(self) -> None:
        self._buffer = ""

    def feed(self, full_text: str) -> list[str]:
        """Given cumulative streamed text, return newly completed sentence chunks."""
        full = " ".join((full_text or "").split())
        if not full:
            return []
        # Only consider growth beyond what we already committed.
        if not full.startswith(self._buffer) and self._buffer:
            # Model rewrote earlier text — discard pending unfinished piece.
            self._buffer = ""
        delta = full[len(self._buffer) :] if full.startswith(self._buffer) else full
        if not delta:
            return []
        combined = (self._buffer + delta) if full.startswith(self._buffer) else full
        parts = split_sentences(combined)
        if not parts:
            return []
        # Keep last fragment if it does not look finished.
        finished: list[str] = []
        if combined.rstrip()[-1:] in ".!?…":
            finished = merge_tiny_chunks(parts, min_chars=self.min_chars, max_chars=self.max_chars)
            self._buffer = combined
            return finished
        if len(parts) == 1:
            return []
        finished = merge_tiny_chunks(parts[:-1], min_chars=self.min_chars, max_chars=self.max_chars)
        self._buffer = " ".join(finished) if finished else ""
        # Reconstruct committed prefix length
        committed = " ".join(parts[:-1]).strip()
        self._buffer = committed
        return finished

    def flush(self) -> list[str]:
        rem = self._buffer
        # Remainder after last committed is in caller; this flushes nothing extra.
        # Use finalize(full_text) instead for end-of-stream.
        self._buffer = ""
        if rem and rem.rstrip()[-1:] not in ".!?…":
            return merge_tiny_chunks([rem], min_chars=1, max_chars=self.max_chars)
        return []

    def finalize(self, full_text: str) -> list[str]:
        """Return any remaining unspeak chunks from the final text."""
        chunks = self.feed(full_text)
        full = " ".join((full_text or "").split()).strip()
        if not full:
            self.reset()
            return chunks
        spoken_prefix = self._buffer
        rest = full[len(spoken_prefix) :].strip() if full.startswith(spoken_prefix) else full
        self.reset()
        if rest:
            chunks.extend(merge_tiny_chunks(split_sentences(rest) or [rest], min_chars=1, max_chars=self.max_chars))
        return chunks

    @staticmethod
    def segment(text: str) -> list[str]:
        return merge_tiny_chunks(split_sentences(text))
