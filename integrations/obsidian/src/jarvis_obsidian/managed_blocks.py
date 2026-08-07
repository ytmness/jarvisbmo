from __future__ import annotations

import re

BEGIN = "<!-- jarvis:begin {block_id} -->"
END = "<!-- jarvis:end {block_id} -->"


def block_pattern(block_id: str) -> re.Pattern[str]:
    bid = re.escape(block_id)
    return re.compile(
        rf"(<!--\s*jarvis:begin\s+{bid}\s*-->)(.*?)(<!--\s*jarvis:end\s+{bid}\s*-->)",
        re.DOTALL,
    )


def append_or_create_block(body: str, block_id: str, content: str) -> str:
    pat = block_pattern(block_id)
    match = pat.search(body or "")
    chunk = content.strip() + "\n"
    if match:
        inner = match.group(2)
        if not inner.endswith("\n"):
            inner += "\n"
        new_inner = inner + chunk
        return body[: match.start(2)] + new_inner + body[match.end(2) :]
    block = f"\n{BEGIN.format(block_id=block_id)}\n{chunk}{END.format(block_id=block_id)}\n"
    return (body or "").rstrip() + "\n" + block
