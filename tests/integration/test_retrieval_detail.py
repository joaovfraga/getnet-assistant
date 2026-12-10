"""Spec 005 US2 (scenarios 2-4, 6, 7): the opt-in retrieval detail of each search call.

Shape and order per data-model.md §2; sanitization and limits per §3. The detail is built from
the result each search tool already returned to the agent, so the fakes fully determine it.
"""

from __future__ import annotations

import json

from langchain_core.messages import AIMessage

from getnet_assistant.api.models import (
    RETRIEVAL_RESULT_MAX_CHARS,
    RETRIEVAL_TOTAL_MAX_CHARS,
    TRUNCATION_MARKER,
)
from getnet_assistant.tools.web import WebResult
from tests.fakes.contract import assert_chat_response
from tests.fakes.decisions import execute
from tests.fakes.scripted_model import tool_call, tool_calls

BR = "https://site.getnet.com.br"
URL_STRONG = f"{BR}/duvidas/maquininha/?modal_open=strong-hit&utm_source=x"
URL_MID = f"{BR}/duvidas/maquininha/mid-hit/"
URL_WEAK = f"{BR}/duvidas/maquininha/weak-hit/"
URL_GLOBAL = "https://getnet.net/en/notitle/"
WEB_URL = "https://weather.example.com/porto-alegre"
WEB_URL_2 = "https://weather.example.com/porto-alegre-2"

# Planted values: a valid CPF, the fixture's synthetic CNPJ, a Luhn-valid card and a key shape
CPF = "529.982.247-25"
CNPJ = "11.222.333/0001-81"
CARD = "4111 1111 1111 1111"
SECRET = "sk-PLANTEDSECRET0000000000000000"


async def ask(harness, message: str, *, include_retrieval: bool | None = True):
    body: dict = {"message": message, "user_id": "cliente1988"}
    if include_retrieval is not None:
        body["include_retrieval"] = include_retrieval
    async with harness.client() as client:
        return await client.post("/v1/chat", json=body)


def _plant_hits(harness):
    harness.retriever.add(
        ["zz-maquininha"],
        0.91,
        title="Strong hit",
        url=URL_STRONG,
        section="Seção forte",
        doc_type="faq",
        text="Texto do resultado forte.",
    )
    harness.retriever.add(
        ["zz-maquininha"],
        0.55,
        title="Mid hit",
        url=URL_MID,
        section=None,
        doc_type="page",
        text="Texto do resultado médio.",
    )
    harness.retriever.add(
        ["zz-maquininha"],
        0.21,
        title="Weak hit",
        url=URL_WEAK,
        section="",
        doc_type="page",
        text="Texto do resultado fraco.",
    )
    harness.retriever.add(
        ["zz-maquininha"],
        0.47,
        title="",
        url=URL_GLOBAL,
        source_site="getnet_global",
        section="Global",
        doc_type="page",
        text="Global text.",
    )


def _knowledge_plan(harness, *knowledge_items, answer: str, language: str = "en"):
    harness.script(
        "router", execute([["knowledge"]], {"knowledge": "Answer the question."}, language=language)
    )
    harness.script("knowledge", *knowledge_items)
    harness.script("personality", answer)


def _calls(body: dict) -> list[dict]:
    return [call for agent in body["agents"] for call in agent["tool_calls"]]


# --- Scenario 2: knowledge hits, in rank order, with citation status ---------------------------


async def test_knowledge_hits_shape_order_and_citation(harness):
    _plant_hits(harness)
    _knowledge_plan(
        harness,
        tool_call("search_knowledge_base", query="zz-maquininha"),
        AIMessage(content="Facts."),
        answer=f"Answer.\n\nSources:\n- Strong: {URL_STRONG.replace('&utm_source=x', '')}",
    )

    response = await ask(harness, "How do I fix my machine?")
    assert_chat_response(response)
    body = response.json()

    [call] = _calls(body)
    assert call["name"] == "search_knowledge_base"
    detail = call["retrieval"]
    assert detail["kind"] == "knowledge"
    results = detail["results"]
    assert [r["rank"] for r in results] == [1, 2, 3, 4]
    assert [r["url"] for r in results] == [URL_STRONG, URL_MID, URL_GLOBAL, URL_WEAK]
    assert [r["score"] for r in results] == [0.91, 0.55, 0.47, 0.21]
    for result in results:
        assert set(result) <= {
            "rank",
            "score",
            "title",
            "url",
            "source_site",
            "section",
            "text",
            "below_threshold",
            "source_cited",
            "truncated",
        }
        assert result["truncated"] is False
        assert "used" not in json.dumps(list(result))  # no claim that a chunk was used

    strong, mid, global_hit, weak = results
    assert strong["title"] == "Strong hit" and strong["section"] == "Seção forte"
    assert strong["text"] == "Texto do resultado forte."
    assert strong["source_site"] == "getnet_br"
    # `section` omitted when null or empty, `title` omitted when empty; never invented
    assert "section" not in mid and "section" not in weak
    assert "title" not in global_hit and global_hit["section"] == "Global"
    assert global_hit["source_site"] == "getnet_global"
    # `_kb_sources` rule: below `min_relevant_score` (0.40)
    assert [r["below_threshold"] for r in results] == [False, False, False, True]
    # normalized URL matching against the response `sources` (tracking parameter ignored)
    assert [s["url"] for s in body["sources"]] == [URL_STRONG]
    assert [r["source_cited"] for r in results] == [True, False, False, False]
    assert body["retrieval_findings"] == []


async def test_only_search_calls_carry_retrieval(harness):
    harness.script(
        "router",
        execute(
            [["knowledge", "customer_support"]],
            {"knowledge": "Explain Pix.", "customer_support": "Read the profile."},
        ),
    )
    harness.script(
        "knowledge",
        tool_call("search_knowledge_base", query="pix conta bancária"),
        AIMessage(content="Pix facts."),
    )
    harness.script(
        "customer_support",
        tool_call("get_merchant_profile"),
        AIMessage(content="Profile facts."),
    )
    harness.script("personality", "Answer.")

    response = await ask(harness, "Pix and my profile?")
    assert_chat_response(response)
    by_name = {call["name"]: call for call in _calls(response.json())}
    assert "retrieval" in by_name["search_knowledge_base"]
    assert "retrieval" not in by_name["get_merchant_profile"]


# --- Scenario 3: web results ------------------------------------------------------------------


async def test_web_results_shape_and_order(harness):
    harness.web_search.results = [
        WebResult(title="Forecast", url=WEB_URL, content="Tuesday: 31°C."),
        WebResult(title="Forecast 2", url=WEB_URL_2, content="Wednesday: 28°C."),
    ]
    _knowledge_plan(
        harness,
        tool_call("web_search", query="previsão Porto Alegre 2026-12-08"),
        AIMessage(content="Forecast facts."),
        answer="Tomorrow: 31°C.",
    )

    response = await ask(harness, "Weather tomorrow in Porto Alegre?")
    assert_chat_response(response)
    [call] = _calls(response.json())
    assert call["retrieval"] == {
        "kind": "web",
        "results": [
            {
                "rank": 1,
                "title": "Forecast",
                "url": WEB_URL,
                "snippet": "Tuesday: 31°C.",
                "truncated": False,
            },
            {
                "rank": 2,
                "title": "Forecast 2",
                "url": WEB_URL_2,
                "snippet": "Wednesday: 28°C.",
                "truncated": False,
            },
        ],
    }


# --- Scenario 4: failed, refused and empty calls ---------------------------------------------


async def test_failed_search_has_empty_results(harness):
    harness.retriever.unavailable = True
    harness.web_search.unavailable = True
    _knowledge_plan(
        harness,
        tool_calls(("search_knowledge_base", {"query": "pix"}), ("web_search", {"query": "x"})),
        AIMessage(content="Nothing could be retrieved."),
        answer="I could not check now.",
    )

    response = await ask(harness, "How does Pix work?")
    assert_chat_response(response)
    calls = _calls(response.json())
    assert [(c["name"], c["status"]) for c in calls] == [
        ("search_knowledge_base", "unavailable"),
        ("web_search", "unavailable"),
    ]
    assert [c["retrieval"] for c in calls] == [
        {"kind": "knowledge", "results": []},
        {"kind": "web", "results": []},
    ]


async def test_refused_and_empty_searches_have_empty_results(harness):
    _knowledge_plan(
        harness,
        tool_calls(
            ("search_knowledge_base", {"query": "nothing matches qqq"}),
            ("search_knowledge_base", {"query": "pix"}),
            ("search_knowledge_base", {"query": "pix conta"}),
            ("search_knowledge_base", {"query": "pix chave"}),
        ),
        AIMessage(content="Pix facts."),
        answer="Pix answer.",
    )

    response = await ask(harness, "How does Pix work?")
    assert_chat_response(response)
    calls = _calls(response.json())
    assert [c["status"] for c in calls] == ["ok", "ok", "ok", "budget_exceeded"]
    assert calls[0]["retrieval"] == {"kind": "knowledge", "results": []}  # found nothing
    assert calls[1]["retrieval"]["results"]  # found something
    assert calls[3]["retrieval"] == {"kind": "knowledge", "results": []}  # refused by the cap


# --- Scenario 6: planted personal data and secrets --------------------------------------------


def _plant_sensitive(harness):
    harness.retriever.add(
        ["zz-sensivel"],
        0.9,
        title=f"Título {SECRET}",
        url=f"{BR}/sensivel/",
        section=f"Seção {CPF}",
        doc_type="page",
        text=f"CPF {CPF}, CNPJ {CNPJ}, cartão {CARD}, chave {SECRET}.",
    )
    harness.web_search.results = [
        WebResult(title="Web", url=WEB_URL, content=f"Contato: CPF {CPF}.")
    ]


def _sensitive_plan(harness):
    _knowledge_plan(
        harness,
        tool_calls(
            ("search_knowledge_base", {"query": "zz-sensivel"}), ("web_search", {"query": "q"})
        ),
        AIMessage(content="Facts."),
        answer="Answer without values.",
        language="pt",
    )


def _digits(value: str) -> str:
    return "".join(ch for ch in value if ch.isdigit())


async def test_planted_values_never_in_response_and_counted_apart(harness, settings, clock):
    from tests.conftest import Harness

    _plant_sensitive(harness)
    _sensitive_plan(harness)
    response = await ask(harness, "Pergunta sobre maquininha")
    assert_chat_response(response)
    body = response.json()

    text = response.text
    for value in (CPF, CNPJ, CARD, SECRET):
        assert value not in text
    for value in (CPF, CNPJ, CARD):
        assert _digits(value) not in text
    [kb_call, web_call] = _calls(body)
    [hit] = kb_call["retrieval"]["results"]
    assert hit["title"] == "Título [removed]"
    assert hit["section"] == "Seção ***.***.***-25"
    assert hit["text"] == (
        "CPF ***.***.***-25, CNPJ **.***.***/****-81, cartão **** 1111, chave [removed]."
    )
    [web] = web_call["retrieval"]["results"]
    assert web["snippet"] == "Contato: CPF ***.***.***-25."

    assert body["retrieval_findings"] == [
        {"kind": "personal_data", "action": "mask", "count": 5},
        {"kind": "secret", "action": "removal", "count": 2},
    ]

    # `guardrails` equals the flag-false response for the same request
    other = Harness(settings, clock)
    _plant_sensitive(other)
    _sensitive_plan(other)
    plain = await ask(other, "Pergunta sobre maquininha", include_retrieval=False)
    assert body["guardrails"] == plain.json()["guardrails"]
    assert "retrieval_findings" not in plain.json()


# --- Scenario 7: truncation -------------------------------------------------------------------


def _long(char: str, length: int) -> str:
    return (char * length)[:length]


async def test_truncation_limits_and_budget_order(harness):
    """15 KB hits then 3 web results share the 30,000 budget in response order."""
    short = "s" * 1000
    harness.retriever.add(["zz-longo"], 0.95, title="H1", url=f"{BR}/l1/", text=short)
    for index in range(2, 6):
        harness.retriever.add(
            ["zz-longo"],
            0.95 - index / 100,
            title=f"H{index}",
            url=f"{BR}/l{index}/",
            text=_long("k", 2500),
        )
    harness.web_search.results = [
        WebResult(title="W1", url=WEB_URL, content=_long("w", 2500)),
        WebResult(title="W2", url=WEB_URL_2, content=_long("v", 2500)),
        WebResult(title="W3", url="https://weather.example.com/3", content="ok"),
    ]
    _knowledge_plan(
        harness,
        tool_calls(
            ("search_knowledge_base", {"query": "zz-longo a"}),
            ("search_knowledge_base", {"query": "zz-longo b"}),
            ("search_knowledge_base", {"query": "zz-longo c"}),
            ("web_search", {"query": "w"}),
        ),
        AIMessage(content="Facts."),
        answer="Answer.",
    )

    response = await ask(harness, "Long documents?")
    assert_chat_response(response)
    calls = _calls(response.json())
    kb_results = [r for c in calls[:3] for r in c["retrieval"]["results"]]
    [w1, w2, w3] = calls[3]["retrieval"]["results"]

    assert len(kb_results) == 15
    marker = TRUNCATION_MARKER
    cut = _long("k", RETRIEVAL_RESULT_MAX_CHARS - len(marker)) + marker
    for result in kb_results:
        if result["url"].endswith("/l1/"):
            assert (result["text"], result["truncated"]) == (short, False)  # whole when it fits
        else:
            assert (result["text"], result["truncated"]) == (cut, True)
    # 3 x 1,000 + 12 x 2,000 = 27,000 used: W1 cut at 2,000, W2 cut at the last 1,000
    used = 3 * len(short) + 12 * RETRIEVAL_RESULT_MAX_CHARS
    assert (w1["snippet"], w1["truncated"]) == (
        _long("w", RETRIEVAL_RESULT_MAX_CHARS - len(marker)) + marker,
        True,
    )
    rest = RETRIEVAL_TOTAL_MAX_CHARS - used - RETRIEVAL_RESULT_MAX_CHARS
    assert (w2["snippet"], w2["truncated"]) == (_long("v", rest - len(marker)) + marker, True)
    # Nothing left: the marker does not fit, so the text is empty; metadata is kept
    assert (w3["snippet"], w3["truncated"]) == ("", True)
    assert (w3["rank"], w3["title"], w3["url"]) == (3, "W3", "https://weather.example.com/3")

    lengths = [len(r["text"]) for r in kb_results] + [len(w["snippet"]) for w in (w1, w2, w3)]
    assert max(lengths) <= RETRIEVAL_RESULT_MAX_CHARS
    assert sum(lengths) == RETRIEVAL_TOTAL_MAX_CHARS


async def test_marker_does_not_fit_gives_empty_text(harness, monkeypatch):
    """When fewer characters than the marker remain, the text is `""` with `truncated`."""
    from getnet_assistant.api import models

    monkeypatch.setattr(models, "RETRIEVAL_TOTAL_MAX_CHARS", 30)
    harness.retriever.add(["zz-curto"], 0.9, title="A", url=f"{BR}/a/", text="a" * 25)
    harness.retriever.add(["zz-curto"], 0.8, title="B", url=f"{BR}/b/", text="b" * 25)
    _knowledge_plan(
        harness,
        tool_call("search_knowledge_base", query="zz-curto"),
        AIMessage(content="Facts."),
        answer="Answer.",
    )

    response = await ask(harness, "Short?")
    assert_chat_response(response)
    [call] = _calls(response.json())
    first, second = call["retrieval"]["results"][:2]
    assert (first["text"], first["truncated"]) == ("a" * 25, False)
    assert (second["text"], second["truncated"]) == ("", True)  # 5 left < 12-char marker
    assert second["url"] == f"{BR}/b/" and second["title"] == "B"
