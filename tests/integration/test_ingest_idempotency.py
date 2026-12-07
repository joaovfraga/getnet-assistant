"""Ingestion is repeatable without duplicates and survives failing sources (US3 AS2, FR-011)."""

import hashlib
import io
from dataclasses import dataclass

import pymupdf
import pytest
from qdrant_client import QdrantClient, models

from getnet_assistant.rag.fetchers import FetchError
from getnet_assistant.rag.indexer import Indexer
from getnet_assistant.rag.ingest import run_ingest
from getnet_assistant.rag.sources import SourcesFile

PAGE_A = "https://site.getnet.com.br/crediario/"
PAGE_B = "https://site.getnet.com.br/link-de-pagamento/"
PDF_URL = "https://site.getnet.com.br/wp-content/uploads/manual-teste.pdf"


def page(title: str, sections: dict[str, str]) -> str:
    body = "".join(f"<section><h2>{h}</h2><p>{t}</p></section>" for h, t in sections.items())
    return f"<html><head><title>{title} - Getnet</title></head><body>{body}</body></html>"


def pdf_bytes(lines: list[str]) -> bytes:
    doc = pymupdf.open()
    page_ = doc.new_page()
    y = 72
    for line in lines:
        page_.insert_text((72, y), line)
        y += 18
    return doc.tobytes()


@dataclass
class Doc:
    content: bytes

    @property
    def text(self) -> str:
        return self.content.decode("utf-8")


class FakeFetcher:
    def __init__(self, docs: dict[str, bytes]):
        self.docs = docs
        self.failing: set[str] = set()

    def fetch(self, url: str) -> Doc:
        if url in self.failing or url not in self.docs:
            raise FetchError("HTTP 503")
        return Doc(self.docs[url])

    def fetch_text(self, url: str) -> str:
        return self.fetch(url).text


class CountingEmbedder:
    def __init__(self):
        self.calls = 0
        self.texts = 0

    def __call__(self, texts):
        self.calls += 1
        self.texts += len(texts)
        vectors = []
        for text in texts:
            digest = hashlib.sha256(text.encode()).digest()
            vectors.append([b / 255 for b in (digest * 3)[:8]])
        return vectors


SOURCES = SourcesFile.model_validate(
    {
        "version": 1,
        "sources": [
            {
                "id": "pages",
                "kind": "pages",
                "urls": [PAGE_A, PAGE_B],
                "source_site": "getnet_br",
                "market": "BR",
                "lang": "pt",
            },
            {
                "id": "manual",
                "kind": "pdf",
                "url": PDF_URL,
                "title": "Manual Teste",
                "source_site": "getnet_br",
                "market": "BR",
                "lang": "pt",
            },
        ],
    }
)


@pytest.fixture
def setup():
    fetcher = FakeFetcher(
        {
            PAGE_A: page(
                "Crediário",
                {"Parcelamento": "Parcele em até 48x.", "Taxas": "Variam por emissor."},
            ).encode(),
            PAGE_B: page("Link de Pagamento", {"WhatsApp": "Envie o link pelo WhatsApp."}).encode(),
            PDF_URL: pdf_bytes(
                ["1. Conheça sua Get", "Texto do manual.", "Senha do Lojista 1234", "Fim."]
            ),
        }
    )
    client = QdrantClient(":memory:")
    embedder = CountingEmbedder()
    indexer = Indexer(client, "getnet_kb", embedder, vector_size=8)
    return fetcher, client, embedder, indexer


def _points(client, url=None):
    flt = None
    if url:
        flt = models.Filter(
            must=[models.FieldCondition(key="source_url", match=models.MatchValue(value=url))]
        )
    points, _ = client.scroll("getnet_kb", scroll_filter=flt, limit=1000, with_payload=True)
    return points


def test_second_run_skips_everything(setup):
    fetcher, _client, embedder, indexer = setup
    first = run_ingest(SOURCES, fetcher, indexer, out=io.StringIO())
    assert [r.outcome for r in first] == ["indexed", "indexed", "indexed"]
    count = indexer.count()
    assert count > 0
    calls = embedder.calls

    out = io.StringIO()
    second = run_ingest(SOURCES, fetcher, indexer, out=out)
    assert [r.outcome for r in second] == ["skipped", "skipped", "skipped"]
    assert indexer.count() == count
    assert embedder.calls == calls  # no new embeddings
    assert "skipped 3" in out.getvalue()


def test_password_digits_never_indexed(setup):
    fetcher, client, _, indexer = setup
    run_ingest(SOURCES, fetcher, indexer, out=io.StringIO())
    texts = " ".join(p.payload["text"] for p in _points(client, PDF_URL))
    assert "Texto do manual" in texts
    assert "1234" not in texts


def test_changed_source_replaces_chunks_and_drops_obsolete(setup):
    fetcher, client, _, indexer = setup
    run_ingest(SOURCES, fetcher, indexer, out=io.StringIO())
    assert len(_points(client, PAGE_A)) == 2
    total = indexer.count()

    fetcher.docs[PAGE_A] = page("Crediário", {"Parcelamento": "Agora em até 24x."}).encode()
    results = run_ingest(SOURCES, fetcher, indexer, out=io.StringIO())
    assert [r.outcome for r in results] == ["indexed", "skipped", "skipped"]
    points = _points(client, PAGE_A)
    assert len(points) == 1
    assert "24x" in points[0].payload["text"]
    assert "48x" not in " ".join(p.payload["text"] for p in _points(client))
    assert indexer.count() == total - 1


def test_failing_source_keeps_previous_points(setup):
    fetcher, client, _, indexer = setup
    run_ingest(SOURCES, fetcher, indexer, out=io.StringIO())
    before = {p.id for p in _points(client, PAGE_B)}
    assert before

    fetcher.failing.add(PAGE_B)
    out = io.StringIO()
    results = run_ingest(SOURCES, fetcher, indexer, out=out)
    outcome = {r.url: r for r in results}
    assert outcome[PAGE_B].outcome == "failed"
    assert "FetchError" in outcome[PAGE_B].error
    assert {p.id for p in _points(client, PAGE_B)} == before
    assert "failed" in out.getvalue()


def test_embedding_failure_leaves_previous_points(setup):
    fetcher, client, _embedder, indexer = setup
    run_ingest(SOURCES, fetcher, indexer, out=io.StringIO())
    before = [(p.id, p.payload["text"]) for p in _points(client, PAGE_A)]

    def broken(texts):
        raise RuntimeError("embedding API down")

    indexer.embedder = broken
    fetcher.docs[PAGE_A] = page("Crediário", {"Novo": "Conteúdo novo."}).encode()
    results = run_ingest(SOURCES, fetcher, indexer, out=io.StringIO())
    assert results[0].outcome == "failed"
    assert [(p.id, p.payload["text"]) for p in _points(client, PAGE_A)] == before
