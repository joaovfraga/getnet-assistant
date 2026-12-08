"""Web search: the `WebSearch` protocol and its result types."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from pydantic import BaseModel

from getnet_assistant.guardrails.pii import mask_text


class WebSearchUnavailable(Exception):
    """Web search is not configured or cannot be reached."""


class WebResult(BaseModel):
    title: str
    url: str
    content: str


class WebSearchResponse(BaseModel):
    results: list[WebResult]
    retrieved_at: datetime


class WebSearch(Protocol):
    async def search(self, query: str) -> WebSearchResponse:
        """Search the web. Raises `WebSearchUnavailable` when the provider cannot be used."""
        ...


class TavilyWebSearch:
    """Tavily search (`max_results=5`, `search_depth="basic"`). Without a key it raises
    `WebSearchUnavailable` and makes no network call."""

    def __init__(self, api_key: str | None, clock, max_results: int = 5) -> None:
        self.api_key = api_key or None
        self.clock = clock
        self.max_results = max_results
        self._client = None

    async def search(self, query: str) -> WebSearchResponse:
        if not self.api_key:
            raise WebSearchUnavailable("web_search_unavailable")
        if self._client is None:
            from tavily import AsyncTavilyClient

            self._client = AsyncTavilyClient(api_key=self.api_key)
        query = mask_text(query)[0]  # defense in depth: idempotent on an already masked query
        raw = await self._client.search(query, max_results=self.max_results, search_depth="basic")
        results = [
            WebResult(
                title=str(item.get("title") or item.get("url") or ""),
                url=str(item.get("url") or ""),
                content=str(item.get("content") or "")[:1500],
            )
            for item in (raw or {}).get("results", [])
            if str(item.get("url") or "").startswith(("http://", "https://"))
        ]
        return WebSearchResponse(results=results, retrieved_at=self.clock())
