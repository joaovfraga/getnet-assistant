"""`python -m getnet_assistant.rag.ingest`: build or refresh the knowledge base (FR-011).

Prints one line per source (`indexed | skipped | failed`, chunk count, error) and a total. Exits
with code 1 when the collection has no points at the end.
"""

from __future__ import annotations

import sys
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from getnet_assistant.config import Settings, get_settings
from getnet_assistant.rag.chunker import chunk_html, chunk_pdf
from getnet_assistant.rag.cleaners import clean_html, extract_pdf
from getnet_assistant.rag.fetchers import Fetcher
from getnet_assistant.rag.indexer import Indexer
from getnet_assistant.rag.sources import SourcesFile, Target, expand_source, load_sources

CACHE_DIR = Path("data/cache")


@dataclass
class SourceOutcome:
    source_id: str
    url: str
    outcome: str  # indexed | skipped | failed
    chunks: int
    error: str | None = None

    def line(self) -> str:
        error = f"  error={self.error}" if self.error else ""
        return f"{self.outcome:<8} {self.chunks:>4}  {self.source_id:<20} {self.url}{error}"


def build_payloads(target: Target, fetch: Callable[[str], object]) -> list[dict]:
    fetched = fetch(target.url)
    if target.kind == "pdf":
        return chunk_pdf(target, extract_pdf(fetched.content))  # type: ignore[attr-defined]
    page = clean_html(fetched.text, prefer_main=target.source_site == "getnet_global")  # type: ignore[attr-defined]
    return chunk_html(target, page)


def run_ingest(
    sources: SourcesFile,
    fetcher: Fetcher,
    indexer: Indexer,
    out: TextIO = sys.stdout,
) -> list[SourceOutcome]:
    indexer.ensure_collection()
    results: list[SourceOutcome] = []

    def report(result: SourceOutcome) -> None:
        results.append(result)
        print(result.line(), file=out, flush=True)

    for source in sources.sources:
        try:
            targets = expand_source(source, fetcher.fetch_text)
        except Exception as exc:
            report(SourceOutcome(source.id, source.url or "", "failed", 0, _short(exc)))
            continue
        for target in targets:
            try:
                payloads = build_payloads(target, fetcher.fetch)
                outcome = indexer.index_source(target.url, payloads)
                report(SourceOutcome(source.id, target.url, outcome, len(payloads)))
            except Exception as exc:  # one failing source never stops the run
                report(SourceOutcome(source.id, target.url, "failed", 0, _short(exc)))
    counts = Counter(r.outcome for r in results)
    total_points = indexer.count()
    print(
        f"total: {len(results)} sources | indexed {counts['indexed']} | skipped "
        f"{counts['skipped']} | failed {counts['failed']} | points in collection {total_points}",
        file=out,
        flush=True,
    )
    return results


def _short(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {str(exc)[:160]}"


def openai_embedder(settings: Settings):
    from langchain_openai import OpenAIEmbeddings

    key = settings.openai_key()
    if not key:
        raise SystemExit("OPENAI_API_KEY is required for ingestion (embeddings)")
    embeddings = OpenAIEmbeddings(model=settings.EMBEDDING_MODEL, api_key=key, max_retries=3)
    return embeddings.embed_documents


def main() -> int:
    settings = get_settings()
    sources = load_sources(settings.SOURCES_PATH)
    from qdrant_client import QdrantClient

    client = QdrantClient(url=settings.QDRANT_URL, timeout=30)
    indexer = Indexer(client, settings.QDRANT_COLLECTION, openai_embedder(settings))
    fetcher = Fetcher(
        CACHE_DIR,
        delay_seconds=settings.INGEST_DELAY_SECONDS,
        ttl_hours=settings.INGEST_CACHE_TTL_HOURS,
    )
    try:
        run_ingest(sources, fetcher, indexer)
    finally:
        fetcher.close()
    points = indexer.count()
    if points == 0:
        print("error: the knowledge base has no points", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
