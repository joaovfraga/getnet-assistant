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


class QdrantRetriever:
    """Dense retrieval over the `getnet_kb` collection. Errors propagate: the tool turns them
    into `kb_unavailable`."""

    def __init__(self, client, collection: str, embed_query, top_k: int = 5) -> None:
        self.client = client  # qdrant_client.AsyncQdrantClient
        self.collection = collection
        self.embed_query = embed_query  # async (str) -> list[float]
        self.top_k = top_k

    async def search(
        self, query: str, *, source_site: str | None = None, top_k: int | None = None
    ) -> list[KbHit]:
        from qdrant_client import models

        vector = await self.embed_query(query)
        query_filter = None
        if source_site:
            query_filter = models.Filter(
                must=[
                    models.FieldCondition(
                        key="source_site", match=models.MatchValue(value=source_site)
                    )
                ]
            )
        response = await self.client.query_points(
            self.collection,
            query=list(vector),
            limit=top_k or self.top_k,
            query_filter=query_filter,
            with_payload=True,
        )
        hits = []
        for point in response.points:
            payload = point.payload or {}
            hits.append(
                KbHit(
                    text=payload.get("text", ""),
                    title=payload.get("title", ""),
                    url=payload.get("url", ""),
                    section=payload.get("section"),
                    source_site=payload.get("source_site", "getnet_br"),
                    doc_type=payload.get("doc_type", "page"),
                    score=float(point.score),
                )
            )
        return hits
