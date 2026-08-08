from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass


def compute_exact_hash(image_bytes: bytes) -> str:
    return "sha256:" + hashlib.sha256(image_bytes).hexdigest()


def compute_phash(image_bytes: bytes) -> str:
    """Cheap 64-bit average-hash fingerprint (hex). No external image deps."""
    if not image_bytes:
        return "0" * 16
    if len(image_bytes) < 64:
        return hashlib.sha256(image_bytes).hexdigest()[:16]
    step = max(1, len(image_bytes) // 64)
    samples = [image_bytes[i] for i in range(0, len(image_bytes), step)][:64]
    avg = sum(samples) / len(samples)
    bits = "".join("1" if b >= avg else "0" for b in samples)
    return f"{int(bits, 2):016x}"


def hamming_hex(a: str, b: str) -> int:
    ai = int(a, 16)
    bi = int(b, 16)
    return (ai ^ bi).bit_count()


@dataclass
class VisualFingerprint:
    exact_hash: str
    phash: str


class VisualChangeDetector:
    """Detect meaningful visual changes via exact hash and cheap pHash."""

    def __init__(self, *, phash_threshold: int = 5) -> None:
        self.phash_threshold = phash_threshold
        self._last_by_key: dict[str, VisualFingerprint] = {}

    def fingerprint(self, image_bytes: bytes) -> VisualFingerprint:
        return VisualFingerprint(
            exact_hash=compute_exact_hash(image_bytes),
            phash=compute_phash(image_bytes),
        )

    def fingerprint_from_base64(self, data_base64: str) -> VisualFingerprint:
        raw = base64.b64decode(data_base64, validate=False)
        return self.fingerprint(raw)

    def has_meaningful_change(
        self,
        key: str,
        fingerprint: VisualFingerprint,
        *,
        require_change: bool = False,
    ) -> bool:
        """Return True when a meaningful change exists (or no prior baseline)."""
        prior = self._last_by_key.get(key)
        if prior is None:
            self._last_by_key[key] = fingerprint
            return not require_change
        if prior.exact_hash == fingerprint.exact_hash:
            return False
        if hamming_hex(prior.phash, fingerprint.phash) <= self.phash_threshold:
            return False
        self._last_by_key[key] = fingerprint
        return True

    def reset(self, key: str | None = None) -> None:
        if key is None:
            self._last_by_key.clear()
        else:
            self._last_by_key.pop(key, None)
