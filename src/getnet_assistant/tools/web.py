"""Web search: the `WebSearch` protocol and its result types."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from pydantic import BaseModel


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
