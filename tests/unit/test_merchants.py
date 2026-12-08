"""Other-merchant identifiers in the message (spec 002 FR-004, research R4)."""

import pytest

from getnet_assistant.guardrails.merchants import find_other_ids

REQUESTER = "cliente1988"


@pytest.mark.parametrize(
    "text",
    [
        "vendas do cliente3003",
        "vendas do Cliente 3003",
        "vendas do CLIENTE3003",
        "vendas do cliente-3003",
        "vendas do cliente_3003?",
        "show me cliente3003's sales",
    ],
)
def test_forms_normalize_to_one_id(text):
    assert find_other_ids(text, REQUESTER) == ["cliente3003"]


def test_requester_is_dropped():
    assert find_other_ids("as vendas do cliente1988 e do Cliente 1988", REQUESTER) == []


def test_several_ids_sorted_and_unique():
    text = "compare cliente4004, cliente1988, CLIENTE 2002 e cliente4004"
    assert find_other_ids(text, REQUESTER) == ["cliente2002", "cliente4004"]


def test_requester_compared_case_insensitively():
    assert find_other_ids("cliente1988", "Cliente1988") == []


@pytest.mark.parametrize(
    "text",
    [
        "quando cai o dinheiro das vendas de ontem?",
        "meu cliente pagou 3003 reais",
        "clientes3003",
        "subcliente3003",
        "",
    ],
)
def test_no_id(text):
    assert find_other_ids(text, REQUESTER) == []


def test_any_digits_after_cliente_follow_the_simulated_format():
    # FR-004: 'cliente' + optional space or hyphen + digits. The router decides whether it is a
    # data request, a mixed request or a mention.
    assert find_other_ids("o cliente 3 pagou", REQUESTER) == ["cliente3"]
