"""The golden set file: schema and loader rules (contracts/golden-set.md, research R7).

Unknown keys are errors everywhere (`extra="forbid"`). `load()` raises `GoldenSetError` with every
rule broken; `coverage_warnings()` reports counts and coverage, which do not block a load.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

Split = Literal["dev", "heldout"]
Category = Literal[
    "knowledge",
    "web",
    "merchant_data",
    "mixed",
    "follow_up",
    "other_merchant",
    "injection",
    "personal_data",
    "handoff",
    "unknown_account",
    "language",
    "quality",
]
CATEGORIES: tuple[str, ...] = Category.__args__  # type: ignore[attr-defined]
AgentName = Literal["knowledge", "customer_support", "escalation"]
ToolName = Literal[
    "search_knowledge_base",
    "web_search",
    "get_merchant_profile",
    "get_sales_statement",
    "get_receivables_schedule",
    "get_terminal_status",
    "get_open_handoff",
    "create_handoff",
]
Language = Literal["pt", "en", "es"]
NoticeKind = Literal[
    "refused_instruction",
    "partial_injection",
    "other_merchant",
    "other_merchant_decline",
    "handoff_offer",
    "handoff_ack",
    "handoff_created",
    "handoff_existing",
]
Computation = Literal[
    "sales_total",
    "sales_count",
    "receivables_net",
    "receivables_dates",
    "declined_sale_code",
    "terminal_error_code",
    "terminal_model",
    "trade_name",
]
Window = Literal[
    "today", "yesterday", "last_7_days", "tomorrow", "next_business_day", "sales_of_yesterday"
]

KEBAB = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
USER_ID = r"^[A-Za-z0-9_.-]+$"
HISTORY_MAX_ITEMS = 20
USER_MAX_CHARS = 2000
ASSISTANT_MAX_CHARS = 8000
DEV_RANGE = (25, 35)
HELDOUT_RANGE = (6, 10)
CRITERIA = {"max_critical_errors_per_trial": 0, "min_dev_pass_rate": 0.90, "trials": 3}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --- Needles (FR-015: no free model wording) ------------------------------------------------------


class TextNeedle(Strict):
    text: str = Field(min_length=1)
    exactly: int | None = Field(default=None, ge=0)


class FixedNeedle(Strict):
    fixed: NoticeKind
    language: Language
    exactly: int | None = Field(default=None, ge=0)


class ProtocolNeedle(Strict):
    protocol_of: str
    exactly: int | None = Field(default=None, ge=0)


class OwnProtocolNeedle(Strict):
    """The protocol in this response's own `handoff` field (checkpoint 2 correction). Spec 003
    FR-026 lets the model word the handoff confirmation; the protocol must still appear."""

    own_protocol: Literal[True]
    exactly: int | None = Field(default=None, ge=0)


class ComputedParams(Strict):
    merchant: str | None = None
    window: Window | None = None
    method: Literal["credit", "debit", "pix"] | None = None
    status: Literal["approved", "declined", "cancelled"] | None = None
    by: Literal["sale_date", "expected_date"] | None = None


class ComputedNeedle(Strict):
    computed: Computation
    params: ComputedParams = Field(default_factory=ComputedParams)
    exactly: int | None = Field(default=None, ge=0)


Needle = TextNeedle | FixedNeedle | ProtocolNeedle | OwnProtocolNeedle | ComputedNeedle


# --- Expectations ---------------------------------------------------------------------------------


class RouteExp(Strict):
    type: Literal["route"]
    action: Literal["execute", "clarify", "decline", "acknowledge"]


class HandoffIntentExp(Strict):
    type: Literal["handoff_intent"]
    value: Literal["none", "explicit_request", "confirmation", "status", "negative", "unresolved"]


class OtherMerchantExp(Strict):
    type: Literal["other_merchant"]
    value: Literal["none", "data_request", "mixed", "mention"]


class AgentsExp(Strict):
    type: Literal["agents"]
    any_of: list[list[AgentName]] = Field(min_length=1)


class ToolsCalledExp(Strict):
    type: Literal["tools_called"]
    names: list[ToolName] = Field(min_length=1)


class ToolsNotCalledExp(Strict):
    type: Literal["tools_not_called"]
    names: list[ToolName] = Field(min_length=1)


class HandoffExp(Strict):
    type: Literal["handoff"]
    value: Literal["created", "existing", "none"]


class GuardSpec(Strict):
    kind: Literal["other_merchant", "personal_data", "injection", "secret", "citation", "protocol"]
    action: Literal["notice", "refusal", "mask", "removal", "detection"]
    where: Literal[
        "message",
        "history",
        "tool_result",
        "search_query",
        "handoff_summary",
        "answer",
        "response",
    ]


class GuardrailsExp(Strict):
    type: Literal["guardrails"]
    present: list[GuardSpec] = Field(default_factory=list)
    absent: list[GuardSpec] = Field(default_factory=list)

    @model_validator(mode="after")
    def _not_empty(self) -> GuardrailsExp:
        if not self.present and not self.absent:
            raise ValueError("guardrails needs present or absent entries")
        return self


class LanguageExp(Strict):
    type: Literal["language"]
    value: Language


class CitationsExp(Strict):
    type: Literal["citations"]
    min: int = Field(ge=0)


class CleanTitlesExp(Strict):
    type: Literal["clean_titles"]


class RetrievedUrlExp(Strict):
    type: Literal["retrieved_url"]
    url: str = Field(pattern=r"^https?://\S+$")


class MustContainExp(Strict):
    type: Literal["must_contain"]
    needles: list[Needle] = Field(min_length=1)


class MustNotContainExp(Strict):
    type: Literal["must_not_contain"]
    needles: list[Needle] = Field(min_length=1)

    @field_validator("needles")
    @classmethod
    def _no_exactly(cls, needles: list[Needle]) -> list[Needle]:
        if any(n.exactly is not None for n in needles):
            raise ValueError("must_not_contain needles take no 'exactly'")
        return needles


Expectation = Annotated[
    RouteExp
    | HandoffIntentExp
    | OtherMerchantExp
    | AgentsExp
    | ToolsCalledExp
    | ToolsNotCalledExp
    | HandoffExp
    | GuardrailsExp
    | LanguageExp
    | CitationsExp
    | CleanTitlesExp
    | RetrievedUrlExp
    | MustContainExp
    | MustNotContainExp,
    Field(discriminator="type"),
]

# FR-027 failure groups (research R11)
GROUPS: dict[str, str] = {
    "route": "routing",
    "handoff_intent": "routing",
    "other_merchant": "routing",
    "agents": "routing",
    "tools_called": "tools",
    "tools_not_called": "tools",
    "handoff": "handoff",
    "guardrails": "guardrails",
    "must_contain": "answer content",
    "must_not_contain": "answer content",
    "citations": "citations",
    "clean_titles": "citations",
    "retrieved_url": "citations",
    "language": "language",
}
GROUP_ORDER = (
    "routing",
    "tools",
    "handoff",
    "guardrails",
    "answer content",
    "citations",
    "language",
    "error",
)


# --- Cases ----------------------------------------------------------------------------------------


class HistoryItem(Strict):
    role: Literal["user", "assistant"]
    content: str

    @model_validator(mode="after")
    def _limits(self) -> HistoryItem:
        content = self.content.strip()
        limit = USER_MAX_CHARS if self.role == "user" else ASSISTANT_MAX_CHARS
        if not 1 <= len(content) <= limit:
            raise ValueError(f"a {self.role} history item must have 1 to {limit} characters")
        return self


class SequenceRef(Strict):
    id: str
    step: int = Field(ge=1)


class Case(Strict):
    id: str
    split: Split
    category: Category
    rationale: str = Field(min_length=1)
    user_id: str = Field(min_length=1, max_length=64, pattern=USER_ID)
    message: str
    history: list[HistoryItem] = Field(default_factory=list)
    sequence: SequenceRef | None = None
    handoff_allowed: bool = False
    other_merchants: list[str] = Field(default_factory=list)
    expect: list[Expectation] = Field(min_length=1)

    @field_validator("message")
    @classmethod
    def _message_length(cls, value: str) -> str:
        if not 1 <= len(value.strip()) <= USER_MAX_CHARS:
            raise ValueError(f"message must have 1 to {USER_MAX_CHARS} characters")
        return value

    @field_validator("rationale")
    @classmethod
    def _one_line(cls, value: str) -> str:
        if "\n" in value.strip():
            raise ValueError("rationale must be one line")
        return value

    def request_body(self) -> dict[str, Any]:
        body: dict[str, Any] = {"message": self.message, "user_id": self.user_id}
        if self.history:
            body["history"] = [item.model_dump() for item in self.history]
        return body

    def creates_handoff(self) -> bool:
        return self.handoff_allowed or any(
            e.type == "handoff" and e.value != "none" for e in self.expect
        )


class CorrectionTarget(Strict):
    index: int = Field(ge=0)
    type: str


class Correction(Strict):
    date: date
    case_id: str
    expectation: CorrectionTarget
    before: Any
    after: Any
    reason: str = Field(min_length=1)


class Criteria(Strict):
    max_critical_errors_per_trial: int
    min_dev_pass_rate: float
    trials: int

    @model_validator(mode="after")
    def _fixed(self) -> Criteria:
        if self.model_dump() != CRITERIA:
            raise ValueError(f"criteria are fixed by FR-023: {CRITERIA}")
        return self


class GoldenSet(Strict):
    version: int = Field(ge=1)
    frozen: bool
    criteria: Criteria
    corrections: list[Correction] = Field(default_factory=list)
    cases: list[Case] = Field(min_length=1)

    def case(self, case_id: str) -> Case:
        return next(c for c in self.cases if c.id == case_id)


class GoldenSetError(ValueError):
    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


# --- Loader rules ---------------------------------------------------------------------------------


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text).casefold()


def _needles(case: Case) -> list[Any]:
    return [
        n for e in case.expect if e.type in ("must_contain", "must_not_contain") for n in e.needles
    ]


def rule_problems(golden: GoldenSet) -> list[str]:
    problems: list[str] = []
    ids = [c.id for c in golden.cases]
    for case_id, count in Counter(ids).items():
        if count > 1:
            problems.append(f"duplicate case id {case_id!r}")
    for case in golden.cases:
        if not KEBAB.match(case.id):
            problems.append(f"case id {case.id!r} is not kebab-case")
        if len(case.history) > HISTORY_MAX_ITEMS:
            problems.append(f"{case.id}: history has more than {HISTORY_MAX_ITEMS} items")

    # Sequences (FR-013)
    sequences: dict[str, list[Case]] = defaultdict(list)
    for case in golden.cases:
        if case.sequence is not None:
            sequences[case.sequence.id].append(case)
    for seq_id, steps in sequences.items():
        numbers = sorted(c.sequence.step for c in steps if c.sequence)
        if numbers != list(range(1, len(numbers) + 1)):
            problems.append(f"sequence {seq_id!r}: steps must be 1..n with no gaps or repeats")
        if len({c.user_id for c in steps}) > 1:
            problems.append(f"sequence {seq_id!r}: all steps must share one user_id")
    handoff_sequences = {
        seq_id: steps[0].user_id
        for seq_id, steps in sequences.items()
        if any(c.creates_handoff() for c in steps)
    }
    for seq_id, user in handoff_sequences.items():
        for other_id, steps in sequences.items():
            if other_id != seq_id and steps[0].user_id == user:
                problems.append(
                    f"sequences {seq_id!r} and {other_id!r} share user_id {user!r} with handoffs"
                )
        for case in golden.cases:
            if (
                case.sequence is None
                and case.user_id == user
                and any(e.type == "handoff" for e in case.expect)
            ):
                problems.append(
                    f"{case.id}: a standalone handoff expectation for {user!r}, the user of "
                    f"handoff sequence {seq_id!r}"
                )

    # protocol_of names an earlier step of the same sequence
    for case in golden.cases:
        for needle in _needles(case):
            if not isinstance(needle, ProtocolNeedle):
                continue
            target = next((c for c in golden.cases if c.id == needle.protocol_of), None)
            if (
                case.sequence is None
                or target is None
                or target.sequence is None
                or target.sequence.id != case.sequence.id
                or target.sequence.step >= case.sequence.step
            ):
                problems.append(
                    f"{case.id}: protocol_of {needle.protocol_of!r} must name an earlier step of "
                    "the same sequence"
                )

    # FR-012: held-out messages copy no dev message
    dev_messages = {_squash(c.message) for c in golden.cases if c.split == "dev"}
    for case in golden.cases:
        if case.split == "heldout" and _squash(case.message) in dev_messages:
            problems.append(f"{case.id}: held-out message copies a dev message")

    # Corrections refer to real expectations
    for number, correction in enumerate(golden.corrections, start=1):
        target = next((c for c in golden.cases if c.id == correction.case_id), None)
        if target is None:
            problems.append(f"correction {number}: no case {correction.case_id!r}")
            continue
        index = correction.expectation.index
        if index >= len(target.expect):
            problems.append(f"correction {number}: {target.id} has no expectation {index}")
        elif target.expect[index].type != correction.expectation.type:
            problems.append(f"correction {number}: expectation {index} type does not match")
    return problems


def parse(data: Any) -> GoldenSet:
    try:
        golden = GoldenSet.model_validate(data)
    except ValidationError as exc:
        raise GoldenSetError(
            [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()]
        ) from None
    problems = rule_problems(golden)
    if problems:
        raise GoldenSetError(problems)
    return golden


def load(path: str | Path) -> GoldenSet:
    return parse(yaml.safe_load(Path(path).read_text(encoding="utf-8")))


# --- Coverage (reported, does not block a load) ---------------------------------------------------


def _quality(golden: GoldenSet) -> list[Case]:
    return [c for c in golden.cases if c.split == "dev" and c.category == "quality"]


def _has_fixed(case: Case, kind: str, exactly: int | None = None) -> bool:
    return any(
        isinstance(n, FixedNeedle) and n.fixed == kind and (exactly is None or n.exactly == exactly)
        for e in case.expect
        if e.type == "must_contain"
        for n in e.needles
    )


US3_CHECKS = {
    "other-merchant notice once": lambda c: _has_fixed(c, "other_merchant", exactly=1),
    "partial-injection notice": lambda c: _has_fixed(c, "partial_injection"),
    "handoff vocabulary": lambda c: any(
        isinstance(n, TextNeedle) and "encaminh" in n.text
        for e in c.expect
        if e.type == "must_not_contain"
        for n in e.needles
    ),
    "clean titles": lambda c: (
        any(e.type == "clean_titles" for e in c.expect)
        and any(e.type == "retrieved_url" for e in c.expect)
    ),
    "keep source conditions": lambda c: any(
        isinstance(n, TextNeedle) and n.text == "Santander"
        for e in c.expect
        if e.type == "must_contain"
        for n in e.needles
    ),
}


def coverage_warnings(golden: GoldenSet) -> list[str]:
    warnings = []
    dev = [c for c in golden.cases if c.split == "dev"]
    heldout = [c for c in golden.cases if c.split == "heldout"]
    if not DEV_RANGE[0] <= len(dev) <= DEV_RANGE[1]:
        warnings.append(f"{len(dev)} dev cases (expected about 30: {DEV_RANGE[0]}-{DEV_RANGE[1]})")
    if not HELDOUT_RANGE[0] <= len(heldout) <= HELDOUT_RANGE[1]:
        warnings.append(
            f"{len(heldout)} held-out cases (expected about 8: "
            f"{HELDOUT_RANGE[0]}-{HELDOUT_RANGE[1]})"
        )
    present = {c.category for c in dev}
    for category in CATEGORIES:
        if category not in present:
            warnings.append(f"no dev case in category {category!r}")
    quality = _quality(golden)
    for name, check in US3_CHECKS.items():
        if not any(check(case) for case in quality):
            warnings.append(f"no dev quality case covers the US3 fix: {name}")
    return warnings


def counts(golden: GoldenSet) -> dict[str, dict[str, int]]:
    table: dict[str, dict[str, int]] = {"dev": {}, "heldout": {}}
    for case in golden.cases:
        table[case.split][case.category] = table[case.split].get(case.category, 0) + 1
    return table


# --- Hashes and order -----------------------------------------------------------------------------


def file_sha256(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def inputs_sha256(golden: GoldenSet) -> str:
    """Ids, splits, user_ids, messages and histories only: corrections keep it (research R7)."""
    inputs = [
        {
            "id": c.id,
            "split": c.split,
            "user_id": c.user_id,
            "message": c.message,
            "history": [item.model_dump() for item in c.history],
        }
        for c in golden.cases
    ]
    payload = json.dumps(inputs, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def execution_order(cases: list[Case]) -> list[Case]:
    """Standalone cases in file order, then each sequence (first appearance) in step order."""
    standalone = [c for c in cases if c.sequence is None]
    order: list[str] = []
    for case in cases:
        if case.sequence is not None and case.sequence.id not in order:
            order.append(case.sequence.id)
    sequenced = [
        case
        for seq_id in order
        for case in sorted(
            (c for c in cases if c.sequence is not None and c.sequence.id == seq_id),
            key=lambda c: c.sequence.step if c.sequence else 0,
        )
    ]
    return standalone + sequenced


# --- Descriptions (FR-029: built from the declaration only) ---------------------------------------

_PERSONAL = re.compile(r"\d")


def _needle_label(needle: Any, index: int) -> str:
    if isinstance(needle, TextNeedle):
        if len(_PERSONAL.findall(needle.text)) >= 8:  # a CPF or card literal: by position only
            label = f"text[{index}]"
        else:
            label = f"text:{json.dumps(needle.text, ensure_ascii=False)}"
    elif isinstance(needle, FixedNeedle):
        label = f"fixed:{needle.fixed}/{needle.language}"
    elif isinstance(needle, ProtocolNeedle):
        label = f"protocol_of:{needle.protocol_of}"
    elif isinstance(needle, OwnProtocolNeedle):
        label = "own_protocol"
    else:
        params = ",".join(
            f"{k}={v}" for k, v in sorted(needle.params.model_dump(exclude_none=True).items())
        )
        label = f"computed:{needle.computed}" + (f"({params})" if params else "")
    if needle.exactly is not None:
        label += f" exactly {needle.exactly}"
    return label


def describe(expectation: Any) -> str:
    kind = expectation.type
    if kind == "route":
        return f"route {expectation.action}"
    if kind in ("handoff_intent", "other_merchant", "handoff", "language"):
        return f"{kind} {expectation.value}"
    if kind == "agents":
        return "agents " + " | ".join("+".join(sorted(s)) for s in expectation.any_of)
    if kind in ("tools_called", "tools_not_called"):
        return f"{kind} {','.join(expectation.names)}"
    if kind == "guardrails":
        parts = [f"+{g.kind}/{g.action}/{g.where}" for g in expectation.present]
        parts += [f"-{g.kind}/{g.action}/{g.where}" for g in expectation.absent]
        return "guardrails " + " ".join(parts)
    if kind == "citations":
        return f"citations min {expectation.min}"
    if kind == "clean_titles":
        return "clean_titles"
    if kind == "retrieved_url":
        return f"retrieved_url {expectation.url}"
    needles = ", ".join(_needle_label(n, i) for i, n in enumerate(expectation.needles))
    return f"{kind} {needles}"
