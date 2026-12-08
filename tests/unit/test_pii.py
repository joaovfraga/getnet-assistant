"""Personal data detection, masking and the answer check (spec 002 FR-011 to FR-016, R2, R3).

The tables below are the FR-028 adversarial and look-alike sets for personal data.
"""

import pytest

from getnet_assistant.guardrails.pii import (
    SensitiveValues,
    mask_answer,
    mask_data,
    mask_text,
    mask_value,
    normalize_phone,
    scan,
)

CPF = "123.456.789-09"
CNPJ = "12.345.678/0001-95"
CARD = "4111 1111 1111 1111"
EMAIL = "joao.silva@example.com"
MOBILE = "(51) 99876-5432"
LANDLINE = "(51) 3333-4444"
LUHN_SALE_ID = "S1988-20261207-008"  # its 15 digits pass Luhn


def _kinds(text):
    return [(m.kind, m.normalized) for m in scan(text)]


# --- Detection (FR-011, FR-011a) ---------------------------------------------------------------


@pytest.mark.parametrize(
    "text,expected",
    [
        (f"CPF {CPF}", [("cpf", "12345678909")]),
        ("cpf 12345678909", [("cpf", "12345678909")]),
        ("cpf 123 456 789 09 ok", [("cpf", "12345678909")]),
        ("cpf 529.982.247-25", [("cpf", "52998224725")]),
        (f"CNPJ {CNPJ}", [("cnpj", "12345678000195")]),
        ("cnpj 12345678000195", [("cnpj", "12345678000195")]),
        (f"cartão {CARD}", [("card", "4111111111111111")]),
        ("cartão 4111-1111-1111-1111", [("card", "4111111111111111")]),
        ("card 5555555555554444", [("card", "5555555555554444")]),
        ("amex 3782 822463 10005", [("card", "378282246310005")]),
        (f"e-mail {EMAIL}.", [("email", "joao.silva@example.com")]),
        ("E-mail Joao.Silva@Example.COM", [("email", "joao.silva@example.com")]),
        (f"cel {MOBILE}", [("phone", "51998765432")]),
        ("cel 51998765432", [("phone", "51998765432")]),
        ("cel +55 51 99876-5432", [("phone", "51998765432")]),
        ("cel 55 51 99876-5432", [("phone", "51998765432")]),
        ("cel +55 (51) 99876-5432", [("phone", "51998765432")]),
        (f"fixo {LANDLINE}", [("phone", "5133334444")]),
        ("fixo 51 3333 4444", [("phone", "5133334444")]),
        ("(55) 99876-5432", [("phone", "55998765432")]),  # DDD 55, not a country code
        ("url https://x.example/?cpf=12345678909&n=1", [("cpf", "12345678909")]),
        (
            f"cel 11 98765-4321 e CPF {CPF}",
            [("phone", "11987654321"), ("cpf", "12345678909")],
        ),
        (f"{MOBILE} 12345678909", [("phone", "51998765432"), ("cpf", "12345678909")]),
    ],
)
def test_detection(text, expected):
    assert _kinds(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "cpf 123.456.789-00",  # invalid check digits (US2 AS5)
        "cnpj 22.333.444/0001-05",  # invalid check digits
        "card 4111 1111 1111 1112",  # fails Luhn
        "cel (20) 99876-5432",  # 20 is not a DDD
        "cel 11 1234 5678",  # 10 digits must have 2-5 after the DDD
        "cel (51) 89876-5432",  # 11 digits must have 9 after the DDD
        "fixo (51) 6333-4444",
        "00000000000",
        "111.111.111-11",  # all equal digits pass the naive CPF check
        "00.000.000/0000-00",
        "0000 0000 0000 0000",
        "0800-648-8000",
        "4002-4000",
    ],
)
def test_invalid_numbers_are_not_detected(text):
    assert scan(text) == []


@pytest.mark.parametrize(
    "text",
    [
        "R$ 1.234,56",
        "R$1234,56 e US$ 12.345.678,90",
        "€ 99,90",
        "123.456.789,01",  # an amount with a decimal comma
        "2026-12-07",
        "2026-12-07T09:15:00-03:00",
        "07/12/2026",
        "às 10:30:15",
        "10h30",
        "erro ADQ 4-91",
        "ADQ 1-18",
        LUHN_SALE_ID,
        "S1988-20261207-001",
        "R1988-20261207-001-1",
        "D1988-001",
        "T1988-01",
        "final 1111",
        '{"card_last4": "1111", "serial_last4": "7788", "account_last4": "4321"}',
        '"amount": "11.07", "net": "10.68"',
        "venda S1988-20261207-008 de 2026-12-07T08:11:37-03:00 no T1988-01",
    ],
)
def test_look_alikes_are_never_detected(text):
    assert scan(text) == []


# --- Masked forms (FR-013) ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "text,masked",
    [
        (f"CPF {CPF}", "CPF ***.***.***-09"),
        ("cpf 12345678909!", "cpf ***.***.***-09!"),
        ("(12345678909)", "(***.***.***-09)"),
        (f"CNPJ {CNPJ}", "CNPJ **.***.***/****-95"),
        (f"cartão {CARD} ok", "cartão **** 1111 ok"),
        ("amex 378282246310005", "amex **** 0005"),
        (f"cel {MOBILE}", "cel (**) *****-5432"),
        ("cel +55 51 99876-5432.", "cel (**) *****-5432."),
        (f"fixo {LANDLINE}", "fixo (**) ****-4444"),
        ("tel (51998765432)", "tel ((**) *****-5432)"),
        (f"mail {EMAIL}", "mail j***@example.com"),
    ],
)
def test_masked_forms(text, masked):
    assert mask_text(text)[0] == masked


@pytest.mark.parametrize(
    "kind,value,masked",
    [
        ("cpf", CPF, "***.***.***-09"),
        ("cnpj", "22.333.444/0001-05", "**.***.***/****-05"),  # no validation for known fields
        ("card", CARD, "**** 1111"),
        ("phone", "+55 51 99876-5432", "(**) *****-5432"),
        ("phone", LANDLINE, "(**) ****-4444"),
        ("email", EMAIL, "j***@example.com"),
    ],
)
def test_mask_value(kind, value, masked):
    assert mask_value(kind, value) == masked


def test_mask_text_counts_and_records():
    record = SensitiveValues()
    text = f"{CPF} {CNPJ} {CARD} {EMAIL} {MOBILE}"
    masked, counts = mask_text(text, record=record)
    assert counts == {"cpf": 1, "cnpj": 1, "card": 1, "email": 1, "phone": 1}
    for kind, value in [
        ("cpf", "12345678909"),
        ("cnpj", "12345678000195"),
        ("card", "4111111111111111"),
        ("email", "joao.silva@example.com"),
        ("phone", "51998765432"),
    ]:
        assert record.contains(kind, value)
    assert "123" not in masked.replace("***", "")


def test_mask_text_is_idempotent():
    once, _ = mask_text(f"{CPF} {CNPJ} {CARD} {EMAIL} {MOBILE} +55 51 3333-4444")
    twice, counts = mask_text(once)
    assert twice == once
    assert sum(counts.values()) == 0


def test_mask_data_walks_dicts_and_lists():
    data = {"a": [CPF, {"b": EMAIL}], "n": 3, "ok": "2026-12-07", "t": (CARD,)}
    assert mask_data(data) == {
        "a": ["***.***.***-09", {"b": "j***@example.com"}],
        "n": 3,
        "ok": "2026-12-07",
        "t": ["**** 1111"],
    }


def test_sensitive_values_repr_shows_counts_only():
    record = SensitiveValues()
    mask_text(f"{CPF} {EMAIL}", record=record)
    shown = repr(record) + str(record)
    assert "12345678909" not in shown and "joao" not in shown
    assert "cpf=1" in shown and "email=1" in shown


# --- The answer check (FR-012a, FR-012b) -------------------------------------------------------


def test_answer_always_masks_cpf_and_cards():
    answer = "O CPF 529.982.247-25 e o cartão 5555 5555 5555 4444 aparecem no site."
    masked, count = mask_answer(answer, SensitiveValues())
    assert masked == "O CPF ***.***.***-25 e o cartão **** 4444 aparecem no site."
    assert count == 2


def test_answer_masks_cnpj_email_phone_only_when_seen():
    seen = SensitiveValues()
    mask_text(f"meu CNPJ {CNPJ}, e-mail {EMAIL}, cel {MOBILE}", record=seen)
    answer = (
        "Seu CNPJ 12345678000195, e-mail JOAO.SILVA@example.com e cel 51998765432. "
        "Fale com a Getnet: (11) 4002-4000, atendimento@getnet.com.br, CNPJ 11.222.333/0001-81."
    )
    masked, count = mask_answer(answer, seen)
    assert masked == (
        "Seu CNPJ **.***.***/****-95, e-mail J***@example.com e cel (**) *****-5432. "
        "Fale com a Getnet: (11) 4002-4000, atendimento@getnet.com.br, CNPJ 11.222.333/0001-81."
    )
    assert count == 3


def test_answer_keeps_cited_urls():
    url = "https://site.getnet.com.br/duvidas/?cpf=12345678909"
    masked, count = mask_answer(f"Fontes:\n- FAQ: {url}\nCPF 12345678909", SensitiveValues(), [url])
    assert masked == f"Fontes:\n- FAQ: {url}\nCPF ***.***.***-09"
    assert count == 1


# --- The phone comparison for FR-012b (US2 AS12) -----------------------------------------------


@pytest.mark.parametrize(
    "written", ["+55 51 99876-5432", "(51) 99876-5432", "55 51 99876-5432", "51998765432"]
)
def test_normalize_phone(written):
    assert normalize_phone(written) == "51998765432"


def test_normalize_phone_keeps_ddd_55():
    assert normalize_phone("(55) 99876-5432") == "55998765432"
    assert normalize_phone("+55 (55) 99876-5432") == "55998765432"
    assert normalize_phone("(55) 3333-4444") == "5533334444"


@pytest.mark.parametrize(
    "in_message,in_answer",
    [
        ("+55 51 99876-5432", "(51) 99876-5432"),
        ("(51) 99876-5432", "+55 51 99876-5432"),
        ("(51) 99876-5432", "51998765432"),
        ("51998765432", "55 (51) 99876-5432"),
    ],
)
def test_phone_seen_in_message_is_masked_in_any_format(in_message, in_answer):
    seen = SensitiveValues()
    mask_text(f"meu celular é {in_message}", record=seen)
    masked, count = mask_answer(f"Ligaremos para {in_answer}.", seen)
    assert masked == "Ligaremos para (**) *****-5432."
    assert count == 1


def test_other_phone_with_same_last_digits_is_kept():
    seen = SensitiveValues()
    mask_text("meu celular é (51) 99876-5432", record=seen)
    masked, count = mask_answer("Central: (11) 98765-5432.", seen)
    assert masked == "Central: (11) 98765-5432."
    assert count == 0
