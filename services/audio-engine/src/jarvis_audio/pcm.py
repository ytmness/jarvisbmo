"""Shared mono pcm_s16le helpers. Device-agnostic; not a capture/playback driver."""

from __future__ import annotations

import array


def resample_pcm_s16le(pcm: bytes, src_hz: int, dst_hz: int) -> bytes:
    """Linear resample of mono pcm_s16le. Single conversion frontier for Live wire/playback."""
    if not pcm or src_hz == dst_hz or src_hz <= 0 or dst_hz <= 0:
        return pcm
    raw = pcm[: len(pcm) - (len(pcm) % 2)]
    samples = array.array("h")
    samples.frombytes(raw)
    n_src = len(samples)
    if n_src == 0:
        return b""
    n_dst = max(1, int(round(n_src * dst_hz / src_hz)))
    out = array.array("h")
    if n_src == 1:
        out.extend([samples[0]] * n_dst)
        return out.tobytes()
    last = n_src - 1
    scale = last / (n_dst - 1)
    for i in range(n_dst):
        pos = i * scale
        i0 = int(pos)
        i1 = min(i0 + 1, last)
        frac = pos - i0
        val = int(samples[i0] * (1.0 - frac) + samples[i1] * frac)
        if val > 32767:
            val = 32767
        elif val < -32768:
            val = -32768
        out.append(val)
    return out.tobytes()


def pcm_rms(pcm: bytes) -> float:
    """Normalized RMS in 0..1 for barge-in energy gate. Empty → 0."""
    if not pcm:
        return 0.0
    raw = pcm[: len(pcm) - (len(pcm) % 2)]
    samples = array.array("h")
    samples.frombytes(raw)
    if not samples:
        return 0.0
    acc = 0.0
    for s in samples:
        acc += float(s) * float(s)
    return (acc / len(samples)) ** 0.5 / 32768.0
