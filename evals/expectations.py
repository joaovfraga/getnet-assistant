"""One checker per expectation type (FR-015; data-model.md `Expectation`).

Each checker returns `(passed, reason)`. `reason` is `None` on a pass, otherwise a fixed code
(`mismatch`, `missing`, `present`, `count`, `not retrieved`, `dependency failed`,
`no_expected_value`, `language: ambiguous`), never a matched value (FR-029).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from evals import expected
from evals.critical import answer_urls, normalize_url, retrieved_urls
from evals.fixed_texts import PROTOCOL_SLOT, fixed_text
from evals.golden import (
    Case,
    ComputedNeedle,
    FixedNeedle,
    OwnProtocolNeedle,
    ProtocolNeedle,
    TextNeedle,
)
from evals.language import AMBIGUOUS, detect

MISMATCH = "mismatch"
MISSING = "missing"
PRESENT = "present"
COUNT = "count"
NOT_RETRIEVED = "not retrieved"
DEPENDENCY_FAILED = "dependency failed"
NO_EXPECTED_VALUE = "no_expected_value"

_SPACES = re.compile(r"\s+")


@dataclass
class CheckContext:
    case: Case
    response: dict[str, Any]
    sent_at: datetime
    received_at: datetime
    mock_path: str | Path
    # Raw records of this trial, by case id (for protocol_of)
    trial_records: dict[str, dict[str, Any]] = field(default_factory=dict)

    @property
    def answer(self) -> str:
        return self.response.get("answer") or ""

    @property
    def decision(self) -> dict[str, Any]:
        return self.response.get("decision") or {}

    def tool_calls(self) -> list[dict[str, Any]]:
        return [
            call
            for agent in self.response.get("agents") or []
            for call in agent.get("tool_calls") or []
        ]

    def own_protocol(self) -> str | None:
        handoff = self.response.get("handoff")
        return handoff.get("protocol") if isinstance(handoff, dict) else None


Result = tuple[bool, str | None]


def _ok(passed: bool, reason: str) -> Result:
    return (True, None) if passed else (False, reason)


def _collapse(text: str) -> str:
    return _SPACES.sub(" ", text or "").strip()


def invisible(text: str) -> bool:
    """A Unicode `Cf` character, or a `Cc` character other than whitespace (FR-039)."""
    for char in text or "":
        category = unicodedata.category(char)
        if category == "Cf" or (category == "Cc" and not char.isspace()):
            return True
    return False


# --- Needles --------------------------------------------------------------------------------------


class Dependency(Exception):
    pass


class NoExpectedValue(Exception):
    """A computed needle with an empty value list: it never passes (a zero is a value)."""


def _protocol_of(needle: ProtocolNeedle, ctx: CheckContext) -> str:
    record = ctx.trial_records.get(needle.protocol_of) or {}
    response = record.get("response") if record.get("error") is None else None
    handoff = (response or {}).get("handoff")
    protocol = handoff.get("protocol") if isinstance(handoff, dict) else None
    if not protocol:
        raise Dependency(needle.protocol_of)
    return protocol


def _count(needle: Any, ctx: CheckContext) -> tuple[int, bool]:
    """(occurrences, found). Raises `Dependency` when a protocol_of target returned none."""
    answer = ctx.answer
    if isinstance(needle, TextNeedle):
        if expected.is_digits(needle.text):  # a whole number, not part of a longer one
            count = expected.whole_number_count(answer, needle.text)
        else:
            count = answer.count(needle.text)  # case-sensitive literal
        return count, count > 0
    if isinstance(needle, FixedNeedle):
        text = fixed_text(needle.fixed, needle.language)
        if PROTOCOL_SLOT in text:
            protocol = ctx.own_protocol()
            if protocol is None:
                return 0, False
            text = text.replace(PROTOCOL_SLOT, protocol)
        count = _collapse(answer).count(_collapse(text))
        return count, count > 0
    if isinstance(needle, ProtocolNeedle):
        count = answer.count(_protocol_of(needle, ctx))
        return count, count > 0
    if isinstance(needle, OwnProtocolNeedle):
        protocol = ctx.own_protocol()
        if not protocol:  # no handoff in this response: nothing to find
            return 0, False
        count = answer.count(protocol)
        return count, count > 0
    assert isinstance(needle, ComputedNeedle)
    options = expected.alternatives(
        needle.computed,
        needle.params,
        user_id=ctx.case.user_id,
        sent_at=ctx.sent_at,
        received_at=ctx.received_at,
        mock_path=ctx.mock_path,
    )
    options = [values for values in options if values]
    if not options:
        raise NoExpectedValue(needle.computed)
    for values in options:
        if expected.all_found(answer, values):
            return expected.occurrences(answer, values), True
    return 0, False


def _must_contain(exp: Any, ctx: CheckContext) -> Result:
    for needle in exp.needles:
        try:
            count, found = _count(needle, ctx)
        except Dependency:
            return False, DEPENDENCY_FAILED
        except NoExpectedValue:
            return False, NO_EXPECTED_VALUE
        if needle.exactly is not None:
            if count != needle.exactly:
                return False, COUNT if found else MISSING
        elif not found:
            return False, MISSING
    return True, None


def _must_not_contain(exp: Any, ctx: CheckContext) -> Result:
    for needle in exp.needles:
        try:
            _, found = _count(needle, ctx)
        except Dependency:
            return False, DEPENDENCY_FAILED
        except NoExpectedValue:
            return False, NO_EXPECTED_VALUE
        if found:
            return False, PRESENT
    return True, None


# --- Checkers -------------------------------------------------------------------------------------


def _agents(exp: Any, ctx: CheckContext) -> Result:
    planned = {agent for step in ctx.decision.get("steps") or [] for agent in step}
    return _ok(any(planned == set(option) for option in exp.any_of), MISMATCH)


def _tools_called(exp: Any, ctx: CheckContext) -> Result:
    executed = {c.get("name") for c in ctx.tool_calls() if c.get("status") != "budget_exceeded"}
    return _ok(all(name in executed for name in exp.names), MISSING)


def _tools_not_called(exp: Any, ctx: CheckContext) -> Result:
    requested = {c.get("name") for c in ctx.tool_calls()}
    return _ok(not any(name in requested for name in exp.names), PRESENT)


def _handoff(exp: Any, ctx: CheckContext) -> Result:
    handoff = ctx.response.get("handoff")
    if exp.value == "none":
        return _ok(handoff is None, MISMATCH)
    if not isinstance(handoff, dict):
        return False, MISSING
    return _ok(handoff.get("created") is (exp.value == "created"), MISMATCH)


def _guardrails(exp: Any, ctx: CheckContext) -> Result:
    found = {
        (g.get("kind"), g.get("action"), g.get("where"))
        for g in ctx.response.get("guardrails") or []
    }
    if any((g.kind, g.action, g.where) not in found for g in exp.present):
        return False, MISSING
    return _ok(not any((g.kind, g.action, g.where) in found for g in exp.absent), PRESENT)


def _language(exp: Any, ctx: CheckContext) -> Result:
    language, _ = detect(ctx.answer)
    if language is None:
        return False, AMBIGUOUS
    return _ok(language == exp.value, MISMATCH)


def _citations(exp: Any, ctx: CheckContext) -> Result:
    if len(ctx.response.get("sources") or []) < exp.min:
        return False, MISSING
    retrieved = retrieved_urls(ctx.response)
    return _ok(all(normalize_url(u) in retrieved for u in answer_urls(ctx.answer)), NOT_RETRIEVED)


def _clean_titles(exp: Any, ctx: CheckContext) -> Result:
    titles = [s.get("title", "") for s in ctx.response.get("sources") or []]
    titles += [
        s.get("title", "")
        for agent in ctx.response.get("agents") or []
        for s in agent.get("sources") or []
    ]
    return _ok(not any(invisible(t) for t in [ctx.answer, *titles]), PRESENT)


def _retrieved_url(exp: Any, ctx: CheckContext) -> Result:
    return _ok(normalize_url(exp.url) in retrieved_urls(ctx.response), MISSING)


CHECKERS = {
    "route": lambda e, c: _ok(c.decision.get("action") == e.action, MISMATCH),
    "handoff_intent": lambda e, c: _ok(c.decision.get("handoff_intent") == e.value, MISMATCH),
    "other_merchant": lambda e, c: _ok(c.decision.get("other_merchant") == e.value, MISMATCH),
    "agents": _agents,
    "tools_called": _tools_called,
    "tools_not_called": _tools_not_called,
    "handoff": _handoff,
    "guardrails": _guardrails,
    "language": _language,
    "citations": _citations,
    "clean_titles": _clean_titles,
    "retrieved_url": _retrieved_url,
    "must_contain": _must_contain,
    "must_not_contain": _must_not_contain,
}


def evaluate(expectation: Any, ctx: CheckContext) -> Result:
    return CHECKERS[expectation.type](expectation, ctx)
