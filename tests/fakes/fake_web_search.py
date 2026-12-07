"""Scripted web search. `retrieved_at` comes from the frozen clock."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from getnet_assistant.tools.web import WebResult, WebSearchResponse, WebSearchUnavailable


@dataclass
class FakeWebSearch:
    clock: Callable[[], datetime]
    results: list[WebResult] = field(default_factory=list)
    unavailable: bool = False
    queries: list[str] = field(default_factory=list)

    async def search(self, query: str) -> WebSearchResponse:
        self.queries.append(query)
        if self.unavailable:
            raise WebSearchUnavailable("web_search_unavailable")
        return WebSearchResponse(results=list(self.results), retrieved_at=self.clock())
