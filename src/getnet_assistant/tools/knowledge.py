"""Knowledge tools (data-model.md §4): `search_knowledge_base` (and `web_search`, US5)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from getnet_assistant.config import Settings
from getnet_assistant.graph.state import Source
from getnet_assistant.rag.retriever import Retriever
from getnet_assistant.tools import AgentTool
from getnet_assistant.tools.web import WebSearch


class SearchArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(
        min_length=1,
        max_length=500,
        description="Search query in Brazilian Portuguese (the knowledge base is in Portuguese).",
    )
    source_site: Literal["getnet_br", "getnet_global"] | None = Field(
        default=None,
        description="Optional filter: getnet_br (Brazil site, help center, manuals) or "
        "getnet_global (getnet.net, English).",
    )


def _kb_sources(result: dict[str, Any]) -> list[Source]:
    """Hits at or above the relevance threshold become sources; weak hits are not cited."""
    threshold = float(result.get("min_relevant_score", 0.0))
    sources = []
    for hit in result.get("hits", []):
        if float(hit.get("score", 0.0)) < threshold:
            continue
        try:
            sources.append(
                Source(title=hit["title"], url=hit["url"], source_site=hit["source_site"])
            )
        except Exception:  # a malformed hit never breaks the answer
            continue
    return sources


def _kb_error(exc: BaseException, timed_out: bool) -> dict[str, Any]:
    if timed_out:
        return {"error": "timeout", "message": "The knowledge base search timed out."}
    return {"error": "kb_unavailable", "message": "The knowledge base is unavailable right now."}


def build_knowledge_tools(
    retriever: Retriever,
    web_search: WebSearch,
    clock: Callable[[], datetime],
    settings: Settings,
) -> list[AgentTool]:
    async def search_knowledge_base(args: SearchArgs) -> dict[str, Any]:
        hits = await retriever.search(
            args.query, source_site=args.source_site, top_k=settings.KB_TOP_K
        )
        return {
            "query": args.query,
            "hits": [
                {
                    "text": h.text,
                    "title": h.title,
                    "url": h.url,
                    "section": h.section,
                    "source_site": h.source_site,
                    "doc_type": h.doc_type,
                    "score": round(h.score, 4),
                }
                for h in hits
            ],
            "best_score": round(max((h.score for h in hits), default=0.0), 4),
            "min_relevant_score": settings.KB_MIN_SCORE,
        }

    return [
        AgentTool(
            name="search_knowledge_base",
            description=(
                "Search Getnet's knowledge base: Getnet Brazil product pages, help center FAQs, "
                "Get Ajuda articles (one per card-machine error code), card-machine manuals "
                "(with error tables) and getnet.net. Write the query in Brazilian Portuguese. "
                "Returns passages with title, URL and a relevance score."
            ),
            args_schema=SearchArgs,
            fn=search_knowledge_base,
            sources=_kb_sources,
            on_error=_kb_error,
        ),
    ]
