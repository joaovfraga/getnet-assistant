"""Knowledge-base retrieval: the `Retriever` protocol and `KbHit`."""

from __future__ import annotations

from typing import Literal, Protocol

from pydantic import BaseModel


class KbHit(BaseModel):
    text: str
    title: str
    url: str
    section: str | None = None
    source_site: Literal["getnet_br", "getnet_global"]
    doc_type: Literal["page", "faq", "manual"] = "page"
    score: float


class Retriever(Protocol):
    async def search(
        self, query: str, *, source_site: str | None = None, top_k: int | None = None
    ) -> list[KbHit]:
        """Return the best hits for `query`. Raises on failure (the tool reports it)."""
        ...
