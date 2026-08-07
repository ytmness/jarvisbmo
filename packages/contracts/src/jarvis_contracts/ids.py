from __future__ import annotations

import secrets
from typing import Literal

IdKind = Literal["ses", "req", "run", "act", "cnf", "evt", "err", "idem"]


def new_id(kind: IdKind) -> str:
    """Generate a prefixed opaque identifier. Never use display names as IDs."""
    return f"{kind}_{secrets.token_urlsafe(12)}"
