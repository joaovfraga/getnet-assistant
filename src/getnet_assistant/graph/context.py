"""Runtime context passed to the graph as `context=` (research.md §R7). Never sent to a model.

Spec 002: the raw message and the request's clear-text sensitive values live here, not in graph
state, so snapshots and future traces never hold them (FR-012c).

Spec 003: the used history items (the last 6) live here too, read only by `input_guard`, and the
process-wide handoff store is passed through it to the escalation tools.

Spec 004 (research R4): `stages` records the router and personality stage times. It is the only
mutable member, it lives for one request, and it survives a cancelled node (state updates do not).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Any

from getnet_assistant.backend.handoffs import HandoffStore, InMemoryHandoffStore
from getnet_assistant.guardrails.pii import SensitiveValues
from getnet_assistant.observability import StageClock

if TYPE_CHECKING:
    from getnet_assistant.api.models import HistoryItem
    from getnet_assistant.backend.repository import MerchantRepository
    from getnet_assistant.config import Settings
    from getnet_assistant.rag.retriever import Retriever
    from getnet_assistant.tools.web import WebSearch


@dataclass(frozen=True)
class RunContext:
    settings: Settings
    models: Mapping[str, Any]  # node name -> BaseChatModel
    retriever: Retriever
    web_search: WebSearch
    repository: MerchantRepository
    clock: Callable[[], datetime]
    deadline: datetime  # aware, real wall-clock time
    user_id: str
    raw_message: str = ""  # the request body message; read only by input_guard
    sensitive: SensitiveValues = field(default_factory=SensitiveValues)
    raw_history: tuple[HistoryItem, ...] = ()  # only the last 6 items; read only by input_guard
    handoffs: HandoffStore = field(default_factory=InMemoryHandoffStore)
    stages: StageClock = field(default_factory=StageClock)
