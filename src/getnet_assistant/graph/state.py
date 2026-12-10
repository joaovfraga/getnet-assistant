"""Typed graph contracts (data-model.md §2).

`RouterDecision` is also the structured output schema sent to the router model in strict mode,
so its fields have no defaults and cross-field rules live in validators, not in the schema.
"""

from __future__ import annotations

import operator
import re
from datetime import datetime
from typing import Annotated, Any, Literal, TypedDict

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from getnet_assistant.guardrails.citations import clean_title
from getnet_assistant.guardrails.findings import GuardrailFinding
from getnet_assistant.guardrails.pii import mask_data

AgentName = Literal["knowledge", "customer_support", "escalation"]
Language = Literal["pt", "en", "es"]
SourceSite = Literal["getnet_br", "getnet_global", "web"]
# Spec 004: `budget_exceeded` = not executed because the tool's per-task cap was reached
ToolStatus = Literal[
    "ok", "error", "timeout", "not_found", "invalid_arguments", "unavailable", "budget_exceeded"
]
AgentStatus = Literal["success", "partial", "failed"]
OtherMerchant = Literal["none", "data_request", "mixed", "mention"]
# Spec 003: what the current message says about talking to a person (research R4)
HandoffIntent = Literal[
    "none", "explicit_request", "confirmation", "status", "negative", "unresolved"
]
HANDOFF_REQUESTS = ("explicit_request", "status")  # rule 10: escalation must be planned

MAX_STEPS = 2
MAX_TASK_CHARS = 500


class AgentTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent: AgentName
    task: str
    required: bool

    @field_validator("task")
    @classmethod
    def _task_length(cls, value: str) -> str:
        value = value.strip()
        if not 1 <= len(value) <= MAX_TASK_CHARS:
            raise ValueError(f"task must have 1 to {MAX_TASK_CHARS} characters")
        return value


class RoutePlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    steps: list[list[AgentName]]
    tasks: list[AgentTask]

    @model_validator(mode="after")
    def _check_plan(self) -> RoutePlan:
        if not 1 <= len(self.steps) <= MAX_STEPS:
            raise ValueError(f"plan must have 1 to {MAX_STEPS} steps, got {len(self.steps)}")
        seen: list[str] = []
        for index, step in enumerate(self.steps, start=1):
            if not step:
                raise ValueError(f"step {index} has no agent")
            for agent in step:
                if agent in seen:
                    raise ValueError(f"agent {agent!r} appears more than once in the plan")
                seen.append(agent)
        task_agents = [t.agent for t in self.tasks]
        for agent in task_agents:
            if agent not in seen:
                raise ValueError(f"task given for agent {agent!r}, which is not in steps")
        for agent in seen:
            count = task_agents.count(agent)
            if count != 1:
                raise ValueError(f"agent {agent!r} needs exactly one task, got {count}")
        return self

    def task_for(self, agent: str) -> AgentTask:
        return next(t for t in self.tasks if t.agent == agent)


class RouterDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["execute", "clarify", "decline", "acknowledge"]
    intent: str
    language: Language
    reason: str
    plan: RoutePlan | None
    missing_information: str | None
    other_merchant: OtherMerchant
    handoff_intent: HandoffIntent

    @model_validator(mode="after")
    def _check_action(self) -> RouterDecision:
        if self.action == "execute":
            if self.plan is None:
                raise ValueError("action 'execute' requires a plan")
            if self.missing_information is not None:
                raise ValueError("action 'execute' requires missing_information to be null")
            # Rule 10 (spec 003): a request for a person or for the handoff status runs escalation
            if self.handoff_intent in HANDOFF_REQUESTS and not self.plans("escalation"):
                raise ValueError(
                    f"action 'execute' with handoff_intent {self.handoff_intent!r} requires an "
                    "escalation task in the plan"
                )
        elif self.action == "clarify":
            if not (self.missing_information and self.missing_information.strip()):
                raise ValueError("action 'clarify' requires missing_information")
            if self.plan is not None:
                raise ValueError("action 'clarify' requires plan to be null")
        else:  # decline and acknowledge (rule 9) plan nothing
            if self.plan is not None:
                raise ValueError(f"action {self.action!r} requires plan to be null")
            if self.missing_information is not None:
                raise ValueError(f"action {self.action!r} requires missing_information to be null")
            if self.action == "acknowledge" and self.handoff_intent != "unresolved":
                raise ValueError("action 'acknowledge' requires handoff_intent 'unresolved'")
        return self

    def plans(self, agent: str) -> bool:
        return self.plan is not None and any(agent in step for step in self.plan.steps)


class Source(BaseModel):
    title: str
    url: str
    source_site: SourceSite

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        """Spec 004 (FR-039): invisible characters never reach a response, the evidence or the
        rebuilt citation section."""
        return clean_title(value)

    @field_validator("url")
    @classmethod
    def _absolute_http_url(cls, value: str) -> str:
        if not re.match(r"^https?://[^\s/]+", value):
            raise ValueError("url must be an absolute http(s) URL")
        return value


class ToolCallRecord(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    status: ToolStatus
    latency_ms: int = Field(ge=0)
    attempts: int = Field(default=1, ge=1)


class TokenUsage(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0

    def __add__(self, other: TokenUsage | None) -> TokenUsage:
        if other is None:
            return self
        return TokenUsage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            total_tokens=self.total_tokens + other.total_tokens,
        )

    __radd__ = __add__

    @classmethod
    def from_metadata(cls, metadata: Any) -> TokenUsage | None:
        if not metadata:
            return None
        return cls(
            input_tokens=int(metadata.get("input_tokens", 0) or 0),
            output_tokens=int(metadata.get("output_tokens", 0) or 0),
            total_tokens=int(metadata.get("total_tokens", 0) or 0),
        )


def sum_usage(*usages: TokenUsage | None) -> TokenUsage | None:
    present = [u for u in usages if u is not None]
    if not present:
        return None
    total = TokenUsage()
    for usage in present:
        total = total + usage
    return total


class HistoryTurn(BaseModel):
    """A used history item after the 002 checks: masked text only, never empty (spec 003)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1)


class HandoffResult(BaseModel):
    """The handoff created or retrieved in this request, read from tool runs (spec 003)."""

    protocol: str = Field(pattern=r"^HD-\d{6}$")
    status: Literal["open"] = "open"
    created: bool


class RetrievalCapture(BaseModel):
    """Spec 005 (data-model §4, research R1): what one executed search call returned to the
    model, kept read-only for the opt-in response detail. Never read by prompts, sources, the
    digest or logs. `call_index` points into `AgentResult.tool_calls`."""

    model_config = ConfigDict(frozen=True)

    call_index: int = Field(ge=0)
    tool: str
    result: dict[str, Any]


class AgentResult(BaseModel):
    agent: AgentName
    step: int = Field(ge=1, le=MAX_STEPS)
    status: AgentStatus
    content: str = ""
    sources: list[Source] = Field(default_factory=list)
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    usage: TokenUsage | None = None
    latency_ms: int = Field(default=0, ge=0)
    error: str | None = None
    handoff: HandoffResult | None = None  # escalation only, set from tool runs (spec 003)
    # Spec 005: internal, never in the response schema as such (see api/models.py)
    retrieval: list[RetrievalCapture] = Field(default_factory=list)


class MerchantContext(BaseModel):
    exists: bool
    account_status: Literal["active", "suspended"] | None = None
    country: Literal["BR"] | None = None

    @model_validator(mode="after")
    def _status_when_missing(self) -> MerchantContext:
        if not self.exists and (self.account_status is not None or self.country is not None):
            raise ValueError("an unknown merchant has no account_status or country")
        return self


class GraphState(TypedDict, total=False):
    request_id: str
    user_id: str
    message: str  # the masked message after injection removal, written by input_guard
    other_merchant_ids: list[str]
    # Spec 003: sanitized used history, ids found only there, fixed offer in the last assistant turn
    history: list[HistoryTurn]
    history_other_merchant_ids: list[str]
    offer_in_previous_turn: bool
    injection_removed: int  # number of attack phrases removed; holds no text
    guardrails: Annotated[list[GuardrailFinding], operator.add]
    cited_sources: list[Source]
    now: datetime
    merchant_context: MerchantContext
    decision: RouterDecision | None
    router_usage: TokenUsage | None
    step_index: int
    findings: Annotated[list[AgentResult], operator.add]
    final_answer: str | None
    answer_origin: Literal["model", "fallback"] | None
    personality_usage: TokenUsage | None


# --- PII masking -----------------------------------------------------------------------------

# One shared masking capability (spec 002 FR-015): kept under its old name for existing imports.
mask_pii = mask_data
