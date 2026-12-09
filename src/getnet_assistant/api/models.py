"""Public API contract (data-model.md §1, contracts/openapi.yaml)."""

from __future__ import annotations

from collections import Counter
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    field_validator,
)

from getnet_assistant.graph.state import (
    AgentName,
    AgentResult,
    AgentStatus,
    AgentTask,
    HandoffIntent,
    Language,
    RouterDecision,
    Source,
    TokenUsage,
    ToolCallRecord,
    sum_usage,
)
from getnet_assistant.guardrails.findings import GuardrailFinding, finding, merge
from getnet_assistant.guardrails.injection import remove_secrets
from getnet_assistant.guardrails.pii import SensitiveValues, mask_answer, mask_data_counted

_AGENT_ORDER = {"customer_support": 0, "knowledge": 1, "escalation": 2}


MESSAGE_MAX_CHARS = 2000
HISTORY_MAX_ITEMS = 20
HISTORY_USED_ITEMS = 6  # only the last 6 items are used (FR-006)


class HistoryItem(BaseModel):
    """A previous turn sent by the client (spec 003). Untrusted, never stored or returned."""

    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    content: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=8000),
        Field(
            description=(
                "Stripped before the length check. A `user` item has at most 2000 characters "
                "(the `message` limit); an `assistant` item at most 8000."
            )
        ),
    ]

    @field_validator("content")
    @classmethod
    def _user_item_length(cls, value: str, info: ValidationInfo) -> str:
        if info.data.get("role") == "user" and len(value) > MESSAGE_MAX_CHARS:
            raise ValueError(f"a user item must have at most {MESSAGE_MAX_CHARS} characters")
        return value


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=2000),
        Field(description="Leading/trailing whitespace is stripped before the length check."),
    ]
    user_id: Annotated[
        str,
        StringConstraints(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$"),
        Field(description="Simulated merchant identifier. Never taken from the message."),
    ]
    history: list[HistoryItem] = Field(
        default=[],
        max_length=HISTORY_MAX_ITEMS,
        description=(
            "Previous turns, oldest first, kept by the client. Absent and empty are equivalent. "
            "Only the last 6 items are used."
        ),
    )


class DecisionView(BaseModel):
    action: Literal["execute", "clarify", "decline", "acknowledge"]
    intent: str
    reason: str
    steps: list[list[AgentName]]
    tasks: list[AgentTask]
    missing_information: str | None
    other_merchant: Literal["none", "data_request", "mixed", "mention"]
    handoff_intent: HandoffIntent


class AgentReport(BaseModel):
    agent: AgentName
    step: int = Field(ge=1, le=2)
    status: AgentStatus
    latency_ms: int = Field(ge=0)
    usage: TokenUsage | None
    tool_calls: list[ToolCallRecord]
    sources: list[Source] = Field(
        description="Every source this agent retrieved, cited in the answer or not."
    )


class HandoffView(BaseModel):
    """Spec 003: the handoff created or retrieved in this request (from the tool result only)."""

    protocol: str = Field(pattern=r"^HD-\d{6}$")
    status: Literal["open"]
    created: bool


class StageTimings(BaseModel):
    """Spec 004 (research R4): router and personality stage durations; null when not run."""

    router_ms: int | None = Field(ge=0)
    personality_ms: int | None = Field(ge=0)


class ChatResponse(BaseModel):
    request_id: str
    trace_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    answer: str
    language: Language
    answer_origin: Literal["model", "fallback"]
    decision: DecisionView
    agents: list[AgentReport]
    sources: list[Source] = Field(description="Only the sources cited in the answer.")
    guardrails: list[GuardrailFinding] = Field(
        description="What the guardrail checks found, per kind, action and location. No values."
    )
    handoff: HandoffView | None = Field(
        description=(
            "The handoff created or retrieved in this request; null otherwise (also null when "
            "the escalation agent failed: no invented protocol)."
        )
    )
    latency_ms: int = Field(ge=0)
    timings: StageTimings
    usage: TokenUsage


class ErrorDetail(BaseModel):
    field: str
    message: str


class ErrorBody(BaseModel):
    code: Literal["validation_error", "internal_error", "request_timeout"]
    message: str
    details: list[ErrorDetail]


class ErrorResponse(BaseModel):
    error: ErrorBody
    request_id: str


def decision_view(decision: RouterDecision) -> DecisionView:
    plan = decision.plan if decision.action == "execute" else None
    return DecisionView(
        action=decision.action,
        intent=decision.intent,
        reason=decision.reason,
        steps=[list(step) for step in plan.steps] if plan else [],
        tasks=list(plan.tasks) if plan else [],
        missing_information=decision.missing_information,
        other_merchant=decision.other_merchant,
        handoff_intent=decision.handoff_intent,
    )


class ResponseScrub:
    """The last check over every public text field written by a model (research R8): secrets
    become `[removed]`; personal data by the answer rules, and tool-call arguments by the full
    masking rules (what was sent)."""

    def __init__(self, sensitive: SensitiveValues | None, settings: Any = None) -> None:
        self.sensitive = sensitive or SensitiveValues()
        self.settings = settings
        self.counts: Counter[str] = Counter()

    def _secrets(self, value: str) -> str:
        cleaned, count = remove_secrets(value, self.settings)
        self.counts["secret"] += count
        return cleaned

    def text(self, value: str) -> str:
        masked, count = mask_answer(self._secrets(value), self.sensitive)
        self.counts["personal_data"] += count
        return masked

    def arguments(self, value: Any) -> Any:
        if isinstance(value, str):
            masked, count = mask_data_counted(self._secrets(value))
            self.counts["personal_data"] += count
            return masked
        if isinstance(value, dict):
            return {key: self.arguments(item) for key, item in value.items()}
        if isinstance(value, list | tuple):
            return [self.arguments(item) for item in value]
        return value

    def source(self, source: Source) -> Source:
        return source.model_copy(update={"title": self.text(source.title)})

    def decision(self, view: DecisionView) -> DecisionView:
        return view.model_copy(
            update={
                "intent": self.text(view.intent),
                "reason": self.text(view.reason),
                "tasks": [t.model_copy(update={"task": self.text(t.task)}) for t in view.tasks],
                "missing_information": (
                    None
                    if view.missing_information is None
                    else self.text(view.missing_information)
                ),
            }
        )

    def findings(self) -> list[GuardrailFinding]:
        return [
            *finding("personal_data", "mask", "response", self.counts["personal_data"]),
            *finding("secret", "removal", "response", self.counts["secret"]),
        ]


def _report(result: AgentResult, scrub: ResponseScrub | None = None) -> AgentReport:
    scrub = scrub or ResponseScrub(None)
    return AgentReport(
        agent=result.agent,
        step=result.step,
        status=result.status,
        latency_ms=result.latency_ms,
        usage=result.usage,
        tool_calls=[
            call.model_copy(update={"arguments": scrub.arguments(call.arguments)})
            for call in result.tool_calls
        ],
        sources=[scrub.source(source) for source in result.sources],
    )


def ordered_findings(findings: list[AgentResult]) -> list[AgentResult]:
    return sorted(findings, key=lambda r: (r.step, _AGENT_ORDER.get(r.agent, 9)))


def dedup_sources(findings: list[AgentResult]) -> list[Source]:
    seen: set[str] = set()
    sources: list[Source] = []
    for result in ordered_findings(findings):
        for source in result.sources:
            if source.url not in seen:
                seen.add(source.url)
                sources.append(source)
    return sources


def _handoff_view(findings: list[AgentResult]) -> HandoffView | None:
    for result in findings:
        if result.agent == "escalation" and result.handoff is not None:
            return HandoffView(**result.handoff.model_dump())
    return None


def build_chat_response(
    state: dict[str, Any],
    request_id: str,
    trace_id: str,
    latency_ms: int,
    sensitive: SensitiveValues | None = None,
    settings: Any = None,
    *,
    timings: StageTimings,
) -> ChatResponse:
    """Build the HTTP 200 body from a final (or fallback-completed) graph state.

    Every public text field goes through the response scrub; each hit is a `response` finding.
    """
    decision: RouterDecision | None = state.get("decision")
    answer = state.get("final_answer")
    if decision is None or not answer:
        raise ValueError("state has no decision or answer")
    findings: list[AgentResult] = list(state.get("findings") or [])
    if decision.action != "execute":
        findings = []
    usage = sum_usage(
        state.get("router_usage"),
        *(r.usage for r in findings),
        state.get("personality_usage"),
    )
    scrub = ResponseScrub(sensitive, settings)
    view = scrub.decision(decision_view(decision))
    agents = [_report(r, scrub) for r in ordered_findings(findings)]
    sources = [scrub.source(s) for s in state.get("cited_sources") or []]
    return ChatResponse(
        request_id=request_id,
        trace_id=trace_id,
        answer=answer,
        language=decision.language,
        answer_origin=state.get("answer_origin") or "model",
        decision=view,
        agents=agents,
        sources=sources,
        guardrails=merge([*(state.get("guardrails") or []), *scrub.findings()]),
        handoff=_handoff_view(findings),
        latency_ms=max(0, latency_ms),
        timings=timings,
        usage=usage or TokenUsage(),
    )
