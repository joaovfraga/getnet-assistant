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

from getnet_assistant.guardrails.findings import GuardrailFinding

AgentName = Literal["knowledge", "customer_support"]
Language = Literal["pt", "en", "es"]
SourceSite = Literal["getnet_br", "getnet_global", "web"]
ToolStatus = Literal["ok", "error", "timeout", "not_found", "invalid_arguments", "unavailable"]
AgentStatus = Literal["success", "partial", "failed"]
OtherMerchant = Literal["none", "data_request", "mixed", "mention"]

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

    action: Literal["execute", "clarify", "decline"]
    intent: str
    language: Language
    reason: str
    plan: RoutePlan | None
    missing_information: str | None
    other_merchant: OtherMerchant

    @model_validator(mode="after")
    def _check_action(self) -> RouterDecision:
        if self.action == "execute":
            if self.plan is None:
                raise ValueError("action 'execute' requires a plan")
            if self.missing_information is not None:
                raise ValueError("action 'execute' requires missing_information to be null")
        elif self.action == "clarify":
            if not (self.missing_information and self.missing_information.strip()):
                raise ValueError("action 'clarify' requires missing_information")
            if self.plan is not None:
                raise ValueError("action 'clarify' requires plan to be null")
        else:
            if self.plan is not None:
                raise ValueError("action 'decline' requires plan to be null")
            if self.missing_information is not None:
                raise ValueError("action 'decline' requires missing_information to be null")
        return self


class Source(BaseModel):
    title: str
    url: str
    source_site: SourceSite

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

_CNPJ = re.compile(r"(?<!\d)\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}(?!\d)")
_CARD = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}(\d{4})(?!\d)")
_CPF = re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)")


def mask_pii(value: Any) -> Any:
    """Mask CNPJ, card-number and CPF patterns in strings (recursively in lists and dicts)."""
    if isinstance(value, str):
        masked = _CNPJ.sub("**.***.***/****-**", value)
        masked = _CARD.sub(lambda m: "**** **** **** " + m.group(1), masked)
        return _CPF.sub("***.***.***-**", masked)
    if isinstance(value, dict):
        return {k: mask_pii(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [mask_pii(v) for v in value]
    return value
