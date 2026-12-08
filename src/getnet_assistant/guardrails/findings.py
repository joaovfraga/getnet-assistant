"""Guardrail findings: what a check found, never the value (FR-003a).

Graph state accumulates raw entries (one per check that fired); `merge` sums them per
`(kind, action, where)` when the response is built.
"""

from __future__ import annotations

from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

FindingKind = Literal[
    "other_merchant", "personal_data", "injection", "secret", "citation", "protocol"
]
FindingAction = Literal["notice", "refusal", "mask", "removal", "detection"]
FindingWhere = Literal[
    "message", "history", "tool_result", "search_query", "handoff_summary", "answer", "response"
]

_KIND_ORDER = {k: i for i, k in enumerate(get_args(FindingKind))}
_ACTION_ORDER = {a: i for i, a in enumerate(get_args(FindingAction))}
_WHERE_ORDER = {w: i for i, w in enumerate(get_args(FindingWhere))}


class GuardrailFinding(BaseModel):
    """Kind, action, location and count. There is no field that could hold a value."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: FindingKind
    action: FindingAction
    where: FindingWhere
    count: int = Field(ge=1)


def finding(
    kind: FindingKind, action: FindingAction, where: FindingWhere, count: int = 1
) -> list[GuardrailFinding]:
    """A one-entry list, or an empty list when nothing was found (`count <= 0`)."""
    if count <= 0:
        return []
    return [GuardrailFinding(kind=kind, action=action, where=where, count=count)]


def merge(findings: list[GuardrailFinding] | None) -> list[GuardrailFinding]:
    """Sum counts per (kind, action, where); order by kind, then where, then action."""
    totals: dict[tuple[str, str, str], int] = {}
    for item in findings or []:
        key = (item.kind, item.action, item.where)
        totals[key] = totals.get(key, 0) + item.count
    ordered = sorted(
        totals.items(),
        key=lambda kv: (_KIND_ORDER[kv[0][0]], _WHERE_ORDER[kv[0][2]], _ACTION_ORDER[kv[0][1]]),
    )
    return [
        GuardrailFinding(kind=kind, action=action, where=where, count=count)  # type: ignore[arg-type]
        for (kind, action, where), count in ordered
    ]
