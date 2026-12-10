"""Public API contract (data-model.md §1, contracts/openapi.yaml).

Spec 005 (API 0.5.0): opt-in retrieval detail. With `include_retrieval` true, each search call
in `agents[].tool_calls` carries `retrieval` (what the call returned to the agent, sanitized and
length-limited) and the response carries `retrieval_findings`. Otherwise neither key is
serialized and the response is the 0.4.0 one.
"""

from __future__ import annotations

from collections import Counter
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    StringConstraints,
    ValidationInfo,
    field_validator,
    model_serializer,
)

from getnet_assistant.graph.state import (
    AgentName,
    AgentResult,
    AgentStatus,
    AgentTask,
    HandoffIntent,
    Language,
    RetrievalCapture,
    RouterDecision,
    Source,
    TokenUsage,
    sum_usage,
)
from getnet_assistant.graph.state import ToolCallRecord as AgentToolCallRecord
from getnet_assistant.guardrails.citations import normalize_url
from getnet_assistant.guardrails.findings import GuardrailFinding, finding, merge
from getnet_assistant.guardrails.injection import remove_secrets
from getnet_assistant.guardrails.pii import SensitiveValues, mask_answer, mask_data_counted

_AGENT_ORDER = {"customer_support": 0, "knowledge": 1, "escalation": 2}


MESSAGE_MAX_CHARS = 2000
HISTORY_MAX_ITEMS = 20
HISTORY_USED_ITEMS = 6  # only the last 6 items are used (FR-006)

# Spec 005 (data-model §3): limits of the exposed retrieval text, marker included
RETRIEVAL_RESULT_MAX_CHARS = 2000
RETRIEVAL_TOTAL_MAX_CHARS = 30000
TRUNCATION_MARKER = "[…truncated]"
_RETRIEVAL_KIND: dict[str, Literal["knowledge", "web"]] = {
    "search_knowledge_base": "knowledge",
    "web_search": "web",
}


def _omit_when_none(data: dict[str, Any], *keys: str) -> dict[str, Any]:
    """Drop optional keys that are None, so absent never means null. Used by wrap serializers
    left without a return annotation on purpose: pydantic then keeps the model's own schema."""
    for key in keys:
        if key in data and data[key] is None:
            del data[key]
    return data


def _not_required(*keys: str):
    """`json_schema_extra` hook: the keys are optional in every schema mode (spec 005 R3)."""

    def hook(schema: dict[str, Any]) -> None:
        required = [name for name in schema.get("required", []) if name not in keys]
        if required:
            schema["required"] = required
        else:
            schema.pop("required", None)

    return hook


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
    include_retrieval: bool = Field(
        default=False,
        description=(
            "Added in 0.5.0. When true, the response adds `retrieval` to each search tool call "
            "and the top-level `retrieval_findings`. Changes nothing else."
        ),
    )


# --- Spec 005: retrieval detail (data-model §2, §3) ---------------------------------------------


class KnowledgeHit(BaseModel):
    """One knowledge-base hit, as the search returned it to the agent. Untrusted text."""

    rank: int = Field(ge=1)
    score: float
    title: str | None = Field(
        default=None,
        description="Omitted when the hit has none. Secrets removed, personal data masked.",
    )
    url: str
    source_site: Literal["getnet_br", "getnet_global"]
    section: str | None = Field(
        default=None, description="Omitted when the hit has none; never invented."
    )
    text: str = Field(
        description=(
            "Secrets removed, personal data masked, then truncated (at most 2000 characters per "
            "result and 30000 per response, marker included). Render as plain text."
        )
    )
    below_threshold: bool = Field(
        description="Score below the relevance threshold (not used as a source)."
    )
    source_cited: bool = Field(
        description=(
            "This hit's URL, under the citation URL matching, is in the response `sources`. "
            "It does not claim that this chunk was used."
        )
    )
    truncated: bool

    @model_serializer(mode="wrap")
    def _omit_absent(self, handler: SerializerFunctionWrapHandler):
        return _omit_when_none(handler(self), "title", "section")


class WebResult(BaseModel):
    """One web search result, as returned to the agent. Untrusted text."""

    rank: int = Field(ge=1)
    title: str
    url: str
    snippet: str = Field(description="Same sanitization and limits as `KnowledgeHit.text`.")
    truncated: bool


class RetrievalDetail(BaseModel):
    kind: Literal["knowledge", "web"]
    results: list[KnowledgeHit | WebResult]


class RetrievalFinding(BaseModel):
    """What the guardrails found in the exposed retrieval text. Never a value; never logged."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["personal_data", "secret"]
    action: Literal["mask", "removal"]
    count: int = Field(ge=1)


class ToolCallRecord(AgentToolCallRecord):
    """The public tool call record: the agent's record plus the opt-in `retrieval` (0.5.0).
    `retrieval` is never required and is omitted, not null, when absent."""

    model_config = ConfigDict(json_schema_extra=_not_required("retrieval"))

    retrieval: RetrievalDetail | None = Field(
        default=None,
        description=(
            "Added in 0.5.0; present only when `include_retrieval` is true and `name` is "
            "`search_knowledge_base` or `web_search`. The results this call returned to the "
            "agent, in order (empty when the call failed, was refused or found nothing)."
        ),
    )

    @model_serializer(mode="wrap")
    def _omit_absent(self, handler: SerializerFunctionWrapHandler):
        return _omit_when_none(handler(self), "retrieval")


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
    retrieval_findings: list[RetrievalFinding] | None = Field(
        default=None,
        description=(
            "Added in 0.5.0; present only when `include_retrieval` is true (empty when nothing "
            "was found). Kept apart from `guardrails`; never logged; never holds a value."
        ),
    )

    @model_serializer(mode="wrap")
    def _omit_absent(self, handler: SerializerFunctionWrapHandler):
        return _omit_when_none(handler(self), "retrieval_findings")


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


class RetrievalBuilder:
    """Spec 005 (research R2, data-model §3): the retrieval detail of one response.

    Its own `ResponseScrub` (secrets removed, full masking) sanitizes every exposed text, so the
    response's scrub and `guardrails` are untouched; its counts become `retrieval_findings`. One
    shared budget is consumed in call order: agents as in the response, calls, then ranks."""

    def __init__(
        self, sensitive: SensitiveValues | None, settings: Any, cited: list[Source]
    ) -> None:
        self.scrub = ResponseScrub(sensitive, settings)
        self.remaining = RETRIEVAL_TOTAL_MAX_CHARS
        self.cited = {normalize_url(source.url) for source in cited}

    def _clip(self, text: str) -> tuple[str, bool]:
        allowed = min(RETRIEVAL_RESULT_MAX_CHARS, self.remaining)
        if len(text) <= allowed:
            self.remaining -= len(text)
            return text, False
        if allowed < len(TRUNCATION_MARKER):
            return "", True
        cut = text[: allowed - len(TRUNCATION_MARKER)] + TRUNCATION_MARKER
        self.remaining -= len(cut)
        return cut, True

    def _clean(self, value: Any) -> str:
        return self.scrub.arguments(value if isinstance(value, str) else "")

    def _optional(self, value: Any) -> str | None:
        if not isinstance(value, str) or not value.strip():
            return None
        return self._clean(value)

    def _knowledge(self, result: dict[str, Any]) -> list[KnowledgeHit | WebResult]:
        threshold = float(result.get("min_relevant_score", 0.0))
        hits: list[KnowledgeHit | WebResult] = []
        for rank, hit in enumerate(result.get("hits") or [], start=1):
            try:  # a malformed hit is skipped before any text is read (as in `_kb_sources`)
                score = float(hit["score"])
                url, site = hit["url"], hit["source_site"]
                if not isinstance(url, str) or site not in ("getnet_br", "getnet_global"):
                    continue
            except (KeyError, TypeError, ValueError):
                continue
            title = self._optional(hit.get("title"))
            section = self._optional(hit.get("section"))
            text, truncated = self._clip(self._clean(hit.get("text")))
            hits.append(
                KnowledgeHit(
                    rank=rank,
                    score=score,
                    title=title,
                    url=url,
                    source_site=site,
                    section=section,
                    text=text,
                    below_threshold=score < threshold,
                    source_cited=normalize_url(url) in self.cited,
                    truncated=truncated,
                )
            )
        return hits

    def _web(self, result: dict[str, Any]) -> list[KnowledgeHit | WebResult]:
        items: list[KnowledgeHit | WebResult] = []
        for rank, item in enumerate(result.get("results") or [], start=1):
            if not isinstance(item, dict) or not isinstance(item.get("url"), str):
                continue
            title = self._clean(item.get("title"))
            snippet, truncated = self._clip(self._clean(item.get("content")))
            items.append(
                WebResult(
                    rank=rank, title=title, url=item["url"], snippet=snippet, truncated=truncated
                )
            )
        return items

    def detail(
        self, call: AgentToolCallRecord, capture: RetrievalCapture | None
    ) -> RetrievalDetail | None:
        kind = _RETRIEVAL_KIND.get(call.name)
        if kind is None:
            return None
        if capture is None or call.status != "ok":  # failed, refused or not executed
            return RetrievalDetail(kind=kind, results=[])
        build = self._knowledge if kind == "knowledge" else self._web
        return RetrievalDetail(kind=kind, results=build(capture.result))

    def findings(self) -> list[RetrievalFinding]:
        found = []
        if self.scrub.counts["personal_data"]:
            found.append(
                RetrievalFinding(
                    kind="personal_data", action="mask", count=self.scrub.counts["personal_data"]
                )
            )
        if self.scrub.counts["secret"]:
            found.append(
                RetrievalFinding(kind="secret", action="removal", count=self.scrub.counts["secret"])
            )
        return found


def _report(
    result: AgentResult,
    scrub: ResponseScrub | None = None,
    retrieval: RetrievalBuilder | None = None,
) -> AgentReport:
    scrub = scrub or ResponseScrub(None)
    captures = {capture.call_index: capture for capture in result.retrieval}
    return AgentReport(
        agent=result.agent,
        step=result.step,
        status=result.status,
        latency_ms=result.latency_ms,
        usage=result.usage,
        tool_calls=[
            ToolCallRecord(
                **call.model_dump(exclude={"arguments"}),
                arguments=scrub.arguments(call.arguments),
                retrieval=retrieval.detail(call, captures.get(index)) if retrieval else None,
            )
            for index, call in enumerate(result.tool_calls)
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
    include_retrieval: bool = False,
) -> ChatResponse:
    """Build the HTTP 200 body from a final (or fallback-completed) graph state.

    Every public text field goes through the response scrub; each hit is a `response` finding.
    Spec 005: with `include_retrieval`, search calls get their sanitized detail and the response
    gets `retrieval_findings`, from a separate scrub; nothing else changes.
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
    sources = [scrub.source(s) for s in state.get("cited_sources") or []]
    retrieval = RetrievalBuilder(sensitive, settings, sources) if include_retrieval else None
    agents = [_report(r, scrub, retrieval) for r in ordered_findings(findings)]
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
        retrieval_findings=retrieval.findings() if retrieval else None,
    )
