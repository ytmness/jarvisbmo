"""Turn model answers into text that SAPI can speak without reading markup aloud."""

from __future__ import annotations

import re

_FENCE_RE = re.compile(r"```[\s\S]*?```", re.MULTILINE)
_INLINE_CODE_RE = re.compile(r"`([^`]+)`")
_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\([^)]+\)")
_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s*", re.MULTILINE)
_BOLD_ITALIC_RE = re.compile(r"(\*\*\*|___|\*\*|__|\*|_)(.*?)\1")
_TABLE_LINE_RE = re.compile(r"^\s*\|.*\|\s*$", re.MULTILINE)
_TABLE_SEP_RE = re.compile(r"^\s*\|?[\s:-]+\|[\s|:-]*$", re.MULTILINE)
_HR_RE = re.compile(r"^\s*([-*_]){3,}\s*$", re.MULTILINE)
_BULLET_RE = re.compile(r"^\s*[-*+]\s+", re.MULTILINE)
_ORDERED_RE = re.compile(r"^\s*\d+[.)]\s+", re.MULTILINE)
_MARKUP_CHARS_RE = re.compile(r"[#*_`~<>{}\\|]+")
_URL_RE = re.compile(r"https?://\S+")
_WS_RE = re.compile(r"[ \t]+")


def for_speech(text: str, *, max_chars: int = 0) -> str:
    """Strip markdown/tables/URLs so TTS does not sound like it is reading code."""
    cleaned = (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not cleaned:
        return ""

    cleaned = _FENCE_RE.sub(" ", cleaned)
    cleaned = _IMAGE_RE.sub(r"\1", cleaned)
    cleaned = _LINK_RE.sub(r"\1", cleaned)
    cleaned = _URL_RE.sub(" ", cleaned)
    cleaned = _INLINE_CODE_RE.sub(r"\1", cleaned)
    cleaned = _TABLE_SEP_RE.sub(" ", cleaned)
    cleaned = _TABLE_LINE_RE.sub(" ", cleaned)
    cleaned = _HR_RE.sub(" ", cleaned)
    cleaned = _HEADING_RE.sub("", cleaned)
    cleaned = _BOLD_ITALIC_RE.sub(r"\2", cleaned)
    cleaned = _BULLET_RE.sub("", cleaned)
    cleaned = _ORDERED_RE.sub("", cleaned)
    cleaned = _MARKUP_CHARS_RE.sub(" ", cleaned)

    lines = []
    for line in cleaned.split("\n"):
        line = _WS_RE.sub(" ", line).strip(" -:\t")
        if line:
            lines.append(line)
    cleaned = " ".join(lines)
    cleaned = _WS_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\s*([,.;:!?])\s*", r"\1 ", cleaned)
    cleaned = re.sub(r"([.!?]){2,}", r"\1", cleaned)
    cleaned = re.sub(r"\s+\.", ".", cleaned)
    cleaned = _WS_RE.sub(" ", cleaned).strip(" .")

    if cleaned and cleaned[-1] not in ".!?…":
        cleaned += "."
    if max_chars and len(cleaned) > max_chars:
        cut = cleaned[: max_chars - 1].rsplit(" ", 1)[0].rstrip(" ,;:")
        cleaned = (cut or cleaned[: max_chars - 1]).rstrip() + "."
    return cleaned
