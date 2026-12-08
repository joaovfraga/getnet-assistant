"""Other-merchant identifiers in the message (FR-004, research R4).

The simulated format is `cliente` followed by digits, case-insensitive, with an optional space,
hyphen or underscore in between. Detection is deterministic; whether the message asks for that
merchant's data is classified by the router in the call it already makes (FR-005).
"""

from __future__ import annotations

import re

_MERCHANT_ID = re.compile(r"\bcliente\s*[-_]?\s*(\d+)\b", re.IGNORECASE)


def normalize_id(value: str) -> str:
    match = _MERCHANT_ID.fullmatch(value.strip())
    return f"cliente{match.group(1)}" if match else value.strip().lower()


def find_other_ids(text: str, requester: str) -> list[str]:
    """Normalized ids (`cliente<digits>`) other than the requester's, sorted and unique."""
    own = normalize_id(requester or "")
    found = {f"cliente{m.group(1)}" for m in _MERCHANT_ID.finditer(text or "")}
    found.discard(own)
    return sorted(found)
