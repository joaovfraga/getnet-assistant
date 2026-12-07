"""Qdrant indexing with per-source change detection (research.md §R5).

Per source: skip when the stored `source_hash` is unchanged; otherwise embed and upsert the new
chunks (deterministic ids), then delete that source's points with another `source_hash`. A
failure before the upsert completes leaves the previous points untouched.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Sequence
from typing import Any, Literal

from qdrant_client import QdrantClient, models

VECTOR_SIZE = 1536
EMBED_BATCH = 64

Embedder = Callable[[list[str]], Sequence[Sequence[float]]]
Outcome = Literal["indexed", "skipped"]


def _match(key: str, value: str) -> models.FieldCondition:
    return models.FieldCondition(key=key, match=models.MatchValue(value=value))


class Indexer:
    def __init__(
        self,
        client: QdrantClient,
        collection: str,
        embedder: Embedder,
        vector_size: int = VECTOR_SIZE,
    ) -> None:
        self.client = client
        self.collection = collection
        self.embedder = embedder
        self.vector_size = vector_size

    def ensure_collection(self) -> None:
        if not self.client.collection_exists(self.collection):
            self.client.create_collection(
                self.collection,
                vectors_config=models.VectorParams(
                    size=self.vector_size, distance=models.Distance.COSINE
                ),
            )
        for field in ("source_url", "source_site"):
            # Fails harmlessly when the index exists or the local client does not support it.
            with contextlib.suppress(Exception):
                self.client.create_payload_index(
                    self.collection, field_name=field, field_schema=models.PayloadSchemaType.KEYWORD
                )

    def stored_hash(self, source_url: str) -> str | None:
        points, _ = self.client.scroll(
            self.collection,
            scroll_filter=models.Filter(must=[_match("source_url", source_url)]),
            limit=1,
            with_payload=["source_hash"],
            with_vectors=False,
        )
        if not points:
            return None
        return (points[0].payload or {}).get("source_hash")

    def index_source(self, source_url: str, payloads: list[dict[str, Any]]) -> Outcome:
        if not payloads:
            raise ValueError("no content extracted")
        new_hash = payloads[0]["source_hash"]
        if self.stored_hash(source_url) == new_hash:
            return "skipped"
        vectors: list[Sequence[float]] = []
        texts = [p["text"] for p in payloads]
        for start in range(0, len(texts), EMBED_BATCH):
            vectors.extend(self.embedder(texts[start : start + EMBED_BATCH]))
        if len(vectors) != len(payloads):
            raise ValueError("embedder returned a wrong number of vectors")
        self.client.upsert(
            self.collection,
            points=[
                models.PointStruct(id=p["chunk_id"], vector=list(v), payload=p)
                for p, v in zip(payloads, vectors, strict=True)
            ],
            wait=True,
        )
        self.client.delete(
            self.collection,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[_match("source_url", source_url)],
                    must_not=[_match("source_hash", new_hash)],
                )
            ),
            wait=True,
        )
        return "indexed"

    def count(self) -> int:
        if not self.client.collection_exists(self.collection):
            return 0
        return self.client.count(self.collection, exact=True).count
