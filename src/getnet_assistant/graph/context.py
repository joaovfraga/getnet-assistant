"""Runtime context passed to the graph as `context=` (research.md §R7). Never sent to a model."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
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
