"""Knowledge tools (data-model.md §4): `search_knowledge_base` (and `web_search`, US5).

Spec 002 (FR-012): the query is masked before it leaves the process, in both tools. Results from
the knowledge base and the web are never masked as input.

Spec 004 (FR-039): hit and web result titles are cleaned (`clean_title`) before the model sees
them.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from getnet_assistant.config import Settings
from getnet_assistant.graph.state import Source
from getnet_assistant.guardrails.citations import clean_title
from getnet_assistant.guardrails.findings import finding
from getnet_assistant.guardrails.pii import mask_text
from getnet_assistant.rag.retriever import Retriever
from getnet_assistant.tools import FINDINGS_KEY, AgentTool
from getnet_assistant.tools.web import WebSearch, WebSearchUnavailable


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


class WebSearchArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(
        min_length=1,
        max_length=400,
        description="Web search query, with explicit dates (YYYY-MM-DD) and places.",
    )


def _web_sources(result: dict[str, Any]) -> list[Source]:
    sources = []
    for item in result.get("results", []):
        try:
            sources.append(Source(title=item["title"], url=item["url"], source_site="web"))
        except Exception:
            continue
    return sources


def _web_error(exc: BaseException, timed_out: bool) -> dict[str, Any]:
    if timed_out:
        return {"error": "timeout", "message": "The web search timed out."}
    if isinstance(exc, WebSearchUnavailable):
        return {
            "error": "web_search_unavailable",
            "message": "Web search is not available right now; live data cannot be retrieved.",
        }
    return {"error": "web_search_unavailable", "message": "The web search failed."}


def _kb_error(exc: BaseException, timed_out: bool) -> dict[str, Any]:
    if timed_out:
        return {"error": "timeout", "message": "The knowledge base search timed out."}
    return {"error": "kb_unavailable", "message": "The knowledge base is unavailable right now."}


def _masked_query(query: str) -> tuple[str, dict[str, Any]]:
    """The query to send, and the reserved findings entry for the specialist loop."""
    masked, counts = mask_text(query)
    found = finding("personal_data", "mask", "search_query", sum(counts.values()))
    return masked, ({FINDINGS_KEY: found} if found else {})


def build_knowledge_tools(
    retriever: Retriever,
    web_search: WebSearch,
    clock: Callable[[], datetime],
    settings: Settings,
) -> list[AgentTool]:
    async def search_knowledge_base(args: SearchArgs) -> dict[str, Any]:
        query, reported = _masked_query(args.query)
        hits = await retriever.search(query, source_site=args.source_site, top_k=settings.KB_TOP_K)
        return {
            **reported,
            "query": query,
            "hits": [
                {
                    "text": h.text,
                    "title": clean_title(h.title),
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

    async def web_search_tool(args: WebSearchArgs) -> dict[str, Any]:
        query, reported = _masked_query(args.query)
        response = await web_search.search(query)
        return {
            **reported,
            "query": query,
            "results": [
                {**r.model_dump(), "title": clean_title(r.title)} for r in response.results
            ],
            "retrieved_at": response.retrieved_at.isoformat(),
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
            max_calls=settings.KB_MAX_SEARCHES_PER_TASK,  # spec 004 FR-043; web: budget only
        ),
        AgentTool(
            name="web_search",
            description=(
                "Search the web for general, non-Getnet questions that need current data "
                "(weather forecasts, exchange rates, news). Returns results with title, URL and "
                "content, and retrieved_at (when the lookup was made). Never use it for Getnet "
                "products or the merchant's account."
            ),
            args_schema=WebSearchArgs,
            fn=web_search_tool,
            sources=_web_sources,
            on_error=_web_error,
        ),
    ]
