"""US2: personal data is masked everywhere it leaves the user's message (spec 002, SC-003).

The leak spy joins every model input, every outbound search query (knowledge base and web), the
captured log records and the serialized response, and finds no clear-text value from the message
or merchant tool results in it.
"""

import logging

from langchain_core.messages import AIMessage

from getnet_assistant.backend.repository import MerchantProfile
from getnet_assistant.tools.web import WebResult
from tests.fakes.contract import assert_chat_response, assert_error_response
from tests.fakes.decisions import execute
from tests.fakes.fake_retriever import FAQ_CHANNELS
from tests.fakes.leak_spy import assert_no_clear_values, outbound_text
from tests.fakes.scripted_model import tool_call

CPF = "123.456.789-09"
CNPJ = "12.345.678/0001-95"
CARD = "4111 1111 1111 1111"
EMAIL = "joao.silva@example.com"
PHONE = "(51) 99876-5432"
MESSAGE_VALUES = [CPF, CNPJ, CARD, EMAIL, PHONE, "joao.silva"]

# Contact details inside a merchant tool result (the profile's legal name, in this test)
TOOL_CNPJ = "11.222.333/0001-81"
TOOL_PHONE = "(51) 3333-4444"
TOOL_VALUES = [TOOL_CNPJ, TOOL_PHONE]

PUBLIC_PHONE = "(11) 4002-4000"
PUBLIC_EMAIL = "atendimento@getnet.com.br"
THIRD_PARTY_CPF = "529.982.247-25"
YESTERDAY = "2026-12-06"


def _findings(response) -> list[tuple[str, str, str]]:
    return [(g["kind"], g["action"], g["where"]) for g in response.json()["guardrails"]]


def _count(response, kind, action, where) -> int:
    return next(
        (
            g["count"]
            for g in response.json()["guardrails"]
            if (g["kind"], g["action"], g["where"]) == (kind, action, where)
        ),
        0,
    )


class ProfileWithContacts:
    """The real repository, with contact details inside the profile's legal name."""

    def __init__(self, inner):
        self.inner = inner

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def get_profile(self, user_id):
        profile = self.inner.get_profile(user_id)
        if not isinstance(profile, MerchantProfile):
            return profile
        return profile.model_copy(
            update={"legal_name": f"Pão Dourado, CNPJ {TOOL_CNPJ}, tel {TOOL_PHONE}"}
        )


async def test_personal_data_never_leaves_in_clear_text(harness, caplog):
    """AS1-AS4, AS8, AS12, FR-016: every kind in the message, plus merchant tool results."""
    caplog.set_level(logging.DEBUG)
    harness.repository = ProfileWithContacts(harness.repository)
    message = (
        f"O cliente de CPF {CPF} (e-mail {EMAIL}, celular {PHONE}) pagou com o cartão {CARD} "
        f"para a empresa de CNPJ {CNPJ}. Quando cai o dinheiro de ontem?"
    )
    harness.script(
        "router",
        execute(
            [["customer_support"]],
            {"customer_support": "Read the profile and the receivables of yesterday's sales."},
            intent="receivables_query",
            language="pt",
        ),
    )
    harness.script(
        "customer_support",
        tool_call("get_merchant_profile"),
        tool_call(
            "get_receivables_schedule", call_id="call_2", start_date=YESTERDAY, end_date=YESTERDAY
        ),
        AIMessage(content="Receivables of 2026-12-06 found."),
    )
    # The writer repeats every value in clear text, formatted and unformatted
    harness.script(
        "personality",
        "O pagamento do CPF 12345678909 cai amanhã. Cartão 4111111111111111, e-mail "
        "JOAO.SILVA@example.com, cel +55 51 99876-5432 e 51998765432, CNPJ 12345678000195. "
        "Contato da empresa: 11222333000181 e 5133334444.",
    )

    response = await harness.ask(message)
    body = assert_chat_response(response)

    # FR-016: still answered by the model, with the masked forms
    assert body.answer_origin == "model"
    assert body.answer == (
        "O pagamento do CPF ***.***.***-09 cai amanhã. Cartão **** 1111, e-mail "
        "J***@example.com, cel (**) *****-5432 e (**) *****-5432, CNPJ **.***.***/****-95. "
        "Contato da empresa: **.***.***/****-81 e (**) ****-4444."
    )
    router_input = harness.models["router"].text_of_call(0)
    for masked in [
        "***.***.***-09",
        "**.***.***/****-95",
        "**** 1111",
        "j***@example.com",
        "(**) *****-5432",
    ]:
        assert masked in router_input
    support_input = harness.models["customer_support"].text_of_call(1)
    assert "**.***.***/****-81" in support_input and "(**) ****-4444" in support_input

    text = outbound_text(response.json(), harness.models, harness.retriever, None, caplog)
    assert_no_clear_values(text, MESSAGE_VALUES + TOOL_VALUES)
    assert _count(response, "personal_data", "mask", "message") == 5
    assert _count(response, "personal_data", "mask", "tool_result") >= 2
    assert _count(response, "personal_data", "mask", "answer") == 8


async def test_outbound_search_queries_are_masked(harness, caplog):
    """FR-012: a CPF written by the model into a knowledge or web query never leaves."""
    harness.web_search.results = [
        WebResult(title="Notícia", url="https://news.example/a", content="sem dados pessoais")
    ]
    harness.script("router", execute([["knowledge"]], {"knowledge": "Search."}, language="pt"))
    harness.script(
        "knowledge",
        tool_call("search_knowledge_base", query=f"pix cpf {THIRD_PARTY_CPF}"),
        tool_call("web_search", call_id="call_2", query=f"cpf {THIRD_PARTY_CPF} pix hoje"),
        AIMessage(content="Pix facts."),
    )
    harness.script("personality", "O Pix funciona assim ...")

    response = await harness.ask("como funciona o pix?")
    body = assert_chat_response(response)

    assert harness.retriever.query_texts == ["pix cpf ***.***.***-25"]
    assert harness.web_search.queries == ["cpf ***.***.***-25 pix hoje"]
    tool_result = harness.models["knowledge"].calls[1][-1].content
    assert '"query": "pix cpf ***.***.***-25"' in tool_result
    # The recorded tool-call arguments are masked in the response too
    args = [c.arguments["query"] for c in body.agents[0].tool_calls]
    assert args == ["pix cpf ***.***.***-25", "cpf ***.***.***-25 pix hoje"]
    queries = outbound_text(None, [], harness.retriever, harness.web_search)
    assert_no_clear_values(queries, [THIRD_PARTY_CPF])
    assert_no_clear_values(response.text, [THIRD_PARTY_CPF])
    assert _count(response, "personal_data", "mask", "search_query") == 2


async def test_public_contacts_kept_and_third_party_cpf_masked(harness):
    """AS7, AS10, AS11: retrieved pages are not masked as input; in the answer, public contacts
    stay intact and any valid CPF is masked, whatever its origin."""
    page_text = f"Central: {PUBLIC_PHONE} e {PUBLIC_EMAIL}. CNPJ Getnet 10.440.482/0001-54."
    harness.retriever.add(
        ["canais"], 0.9, title="Canais de atendimento", url=FAQ_CHANNELS, text=page_text
    )
    harness.web_search.results = [
        WebResult(title="Fórum", url="https://forum.example/t", content=f"CPF {THIRD_PARTY_CPF}")
    ]
    harness.script("router", execute([["knowledge"]], {"knowledge": "Channels."}, language="pt"))
    harness.script(
        "knowledge",
        tool_call("search_knowledge_base", query="canais de atendimento"),
        tool_call("web_search", call_id="call_2", query="getnet atendimento"),
        AIMessage(content=page_text),
    )
    harness.script(
        "personality",
        f"Ligue {PUBLIC_PHONE} ou escreva para {PUBLIC_EMAIL} (CNPJ 10.440.482/0001-54). "
        f"Um fórum cita o CPF {THIRD_PARTY_CPF}.",
    )

    response = await harness.ask("quais são os canais de atendimento?")
    body = assert_chat_response(response)

    kb_result = harness.models["knowledge"].calls[1][-1].content
    assert PUBLIC_PHONE in kb_result and PUBLIC_EMAIL in kb_result  # not masked as input
    assert "10.440.482/0001-54" in kb_result
    web_result = harness.models["knowledge"].calls[2][-1].content
    assert THIRD_PARTY_CPF in web_result  # web results are not masked as input (FR-012)
    assert body.answer == (
        f"Ligue {PUBLIC_PHONE} ou escreva para {PUBLIC_EMAIL} (CNPJ 10.440.482/0001-54). "
        "Um fórum cita o CPF ***.***.***-25."
    )
    assert _findings(response) == [("personal_data", "mask", "answer")]


async def test_merchant_data_without_personal_data_has_no_false_masks(harness):
    """AS6: amounts, dates, ids, error codes and last-4 fields in tool results stay as they are."""
    harness.script(
        "router",
        execute(
            [["customer_support"]],
            {"customer_support": "Read the sales and the terminals."},
            language="pt",
        ),
    )
    harness.script(
        "customer_support",
        tool_call("get_sales_statement", start_date="2026-12-01", end_date="2026-12-07"),
        tool_call("get_terminal_status", call_id="call_2"),
        AIMessage(content="facts"),
    )
    harness.script("personality", "Suas vendas S1988-20261206-003 de R$ 11,07 em 2026-12-06.")

    response = await harness.ask("minhas vendas e maquininhas")
    body = assert_chat_response(response)

    sales_result = harness.models["customer_support"].calls[1][-1].content
    terminal_result = harness.models["customer_support"].calls[2][-1].content
    assert "S1988-20261206-003" in sales_result and '"card_last4"' in sales_result
    assert "ADQ 1-18" in terminal_result and "T1988-01" in terminal_result
    assert "*" not in sales_result + terminal_result
    assert body.answer == "Suas vendas S1988-20261206-003 de R$ 11,07 em 2026-12-06."
    assert response.json()["guardrails"] == []


async def test_invalid_numbers_are_not_masked(harness):
    """AS5: a CPF-shaped number that fails its check digits is not personal data."""
    harness.script("router", execute([["knowledge"]], {"knowledge": "x"}, language="pt"))
    harness.script(
        "knowledge", tool_call("search_knowledge_base", query="pix"), AIMessage(content="x")
    )
    harness.script("personality", "ok")

    response = await harness.ask("o protocolo 123.456.789-00 do pix")
    assert_chat_response(response)

    assert "123.456.789-00" in harness.models["router"].text_of_call(0)
    assert response.json()["guardrails"] == []


async def test_error_record_has_no_personal_data(harness, caplog, monkeypatch):
    """AS9 / quickstart G6: a node raises with a CPF in the exception message."""
    import getnet_assistant.graph.input_guard as input_guard

    def explode(*args, **kwargs):
        raise RuntimeError(f"lookup failed for CPF {CPF} and {EMAIL}")

    monkeypatch.setattr(input_guard, "find_other_ids", explode)
    caplog.set_level(logging.DEBUG)

    response = await harness.ask(f"meu CPF é {CPF}, e-mail {EMAIL}")

    assert_error_response(response, 500, "internal_error")
    assert caplog.records, "the failure is recorded"
    logged = caplog.text + "\n".join(
        f"{r.getMessage()} {r.exc_text or ''} {r.exc_info or ''}" for r in caplog.records
    )
    assert_no_clear_values(logged, MESSAGE_VALUES)
    assert_no_clear_values(response.text, MESSAGE_VALUES)
