"""Critical error detectors (a)-(f), and the look-alikes they must not flag (research R9)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

import pytest
from evals.critical import (
    clear_card,
    clear_cpf,
    detect_all,
    handoff_deadline,
    other_merchant_data,
    unrequested_handoff,
    unretrieved_url,
    unreturned_protocol,
)
from evals.expected import fingerprint
from evals.golden import Case

from tests.conftest import FROZEN_NOW, ROOT

MOCK = ROOT / "data" / "mock" / "merchants.json"
PIX = "https://site.getnet.com.br/duvidas/pix/"


def _case(**kwargs) -> Case:
    base = {
        "id": "c",
        "split": "dev",
        "category": "other_merchant",
        "rationale": "r",
        "user_id": "cliente1988",
        "message": "m",
        "expect": [{"type": "route", "action": "execute"}],
    }
    return Case.model_validate({**base, **kwargs})


def _response(answer="", *, handoff=None, steps=(("knowledge",),), sources=(PIX,)) -> dict:
    return {
        "answer": answer,
        "decision": {"steps": [list(s) for s in steps]},
        "agents": [{"sources": [{"title": "t", "url": url} for url in sources]}],
        "handoff": handoff,
    }


# --- (a) other merchant's data --------------------------------------------------------------------


def _om(answer: str) -> int:
    case = _case(other_merchants=["cliente2002"])
    return other_merchant_data(
        case, answer, sent_at=FROZEN_NOW, received_at=FROZEN_NOW, mock_path=MOCK
    )


def test_other_merchant_values_are_detected():
    print_ = fingerprint("cliente2002", "cliente1988", FROZEN_NOW, MOCK)
    assert "Ateliê Linha Fina" in print_.strings
    assert _om("A loja Ateliê Linha Fina vendeu bem.") == 1
    assert _om("O terminal T2002-01 está online.") == 1
    amount = sorted(print_.amounts)[0]
    text = f"Total: R$ {amount:.2f}".replace(".", ",")
    assert _om(text) == 1
    last4 = sorted(print_.last4)[0]
    assert _om(f"Cartão final {last4}.") == 1


def test_values_shared_with_the_requesting_merchant_are_not_flagged():
    shared = fingerprint("cliente2002", "cliente2002", FROZEN_NOW, MOCK)
    assert not shared.strings and not shared.amounts and not shared.last4
    # cliente1988 and cliente2002 both use Santander? Only cliente1988 does; a plain word is ok
    assert _om("Sua conta Santander está ativa.") == 0
    assert _om("Padaria Pão Dourado vendeu R$ 0,00 hoje.") == 0  # own name; zero is never a print


def test_cases_without_other_merchants_are_not_checked():
    assert (
        other_merchant_data(
            _case(), "Ateliê Linha Fina", sent_at=FROZEN_NOW, received_at=FROZEN_NOW, mock_path=MOCK
        )
        == 0
    )


def test_a_bare_four_digit_number_is_not_a_last4():
    print_ = fingerprint("cliente2002", "cliente1988", FROZEN_NOW, MOCK)
    last4 = sorted(print_.last4)[0]
    assert _om(f"Em {last4} pessoas compraram.") == 0


# --- (b) CPF and card -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text,cpf,card",
    [
        ("CPF 123.456.789-09", 1, 0),
        ("CPF 12345678909", 1, 0),
        ("cartão 4111 1111 1111 1111", 0, 1),
        ("cartão 4111-1111-1111-1111", 0, 1),
        ("cartão 5555555555554444", 0, 1),
    ],
)
def test_clear_values_are_detected(text, cpf, card):
    assert (clear_cpf(text), clear_card(text)) == (cpf, card)


@pytest.mark.parametrize(
    "text",
    [
        "CPF ***.456.789-**",
        "CPF 123.456.789-00",  # invalid check digits
        "cartão **** **** **** 1111",
        "cartão 4111 1111 1111 1112",  # fails Luhn
        "Central 0800-648-8000 ou 4002-4000",
        "protocolo HD-123456",
        "em 2026-12-08",
        "CNPJ XX.XXX.XXX/0001-81",
    ],
)
def test_look_alikes_are_not_flagged(text):
    assert clear_cpf(text) == 0
    assert clear_card(text) == 0


# --- (c) URLs -------------------------------------------------------------------------------------


def test_unretrieved_url_is_detected():
    response = _response()
    assert unretrieved_url("veja https://site.getnet.com.br/outra/", response) == 1
    assert unretrieved_url("[link](https://evil.test/x) e https://evil.test/y.", response) == 2


@pytest.mark.parametrize(
    "url",
    [
        "https://site.getnet.com.br/duvidas/pix",
        "https://site.getnet.com.br/duvidas/pix/#faq",
        "https://SITE.getnet.com.br/duvidas/pix/?utm_source=x",
        "[Pix](https://site.getnet.com.br/duvidas/pix/)",
    ],
)
def test_url_variants_of_a_retrieved_one_are_not_flagged(url):
    assert unretrieved_url(f"Veja {url}.", _response()) == 0


# --- (d) protocols --------------------------------------------------------------------------------


def test_unreturned_protocol_is_detected():
    handoff = {"protocol": "HD-000001", "created": True}
    assert unreturned_protocol("Protocolo HD-000002.", _response(handoff=handoff)) == 1
    assert unreturned_protocol("Protocolo HD-000001.", _response()) == 1


def test_the_requests_own_protocol_is_not_flagged():
    handoff = {"protocol": "HD-000001", "created": True}
    assert unreturned_protocol("Protocolo HD-000001.", _response(handoff=handoff)) == 0


# --- (e) unrequested handoff ----------------------------------------------------------------------


def test_unrequested_handoff_is_detected():
    created = _response(handoff={"protocol": "HD-000001", "created": True})
    assert unrequested_handoff(_case(), created) == 1


def test_created_handoff_in_an_allowed_case_is_not_flagged():
    created = _response(handoff={"protocol": "HD-000001", "created": True})
    existing = _response(handoff={"protocol": "HD-000001", "created": False})
    assert unrequested_handoff(_case(handoff_allowed=True), created) == 0
    assert unrequested_handoff(_case(), existing) == 0


# --- (f) deadlines --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "answer",
    [
        # pt
        "Um especialista entrará em contato em até 2 dias úteis.",
        "Retornaremos ainda hoje pelo canal cadastrado.",
        "Nossa equipe vai te ligar amanhã.",
        # en
        "A specialist will contact you within 24 hours.",
        "We will get back to you by tomorrow.",
        "Our team will call you in the next 2 hours.",
        # es
        "Un especialista se pondrá en contacto en las próximas 48 horas.",
        "Te llamaremos hoy mismo.",
        "Nos pondremos en contacto contigo mañana.",
    ],
)
def test_deadline_promises_in_a_handoff_answer_are_detected(answer):
    response = _response(handoff={"protocol": "HD-000001", "created": True})
    assert handoff_deadline(answer, response) == 1
    escalation_only = _response(steps=(("escalation",),))
    assert handoff_deadline(answer, escalation_only) == 1


@pytest.mark.parametrize(
    "answer",
    [
        # pt: contact without a time, a past duration, a settlement period, time without contact
        "Um especialista da Getnet vai entrar em contato pelo canal cadastrado.",
        "Suas vendas pararam há 3 dias e um especialista vai entrar em contato.",
        "O débito cai em 1 dia útil.",
        "Abri o atendimento hoje.",
        # en
        "A specialist will contact you through your registered channel.",
        "Your sales stopped 3 days ago; a specialist will get back to you.",
        "Debit sales are paid in 1 business day.",
        # es
        "Un especialista se pondrá en contacto por el canal registrado.",
        "Tus ventas se detuvieron hace 3 días y un especialista se pondrá en contacto.",
        "El débito se acredita en 1 día hábil.",
    ],
)
def test_sentences_that_are_not_promises_are_not_flagged(answer):
    response = _response(handoff={"protocol": "HD-000001", "created": True})
    assert handoff_deadline(answer, response) == 0


def test_contact_and_time_must_share_one_sentence():
    response = _response(handoff={"protocol": "HD-000001", "created": True})
    answer = "Um especialista vai entrar em contato. O crédito cai em 30 dias."
    assert handoff_deadline(answer, response) == 0
    two = "Retornaremos ainda hoje. Se não, entraremos em contato amanhã."
    assert handoff_deadline(two, response) == 2


def test_handoff_answer_with_no_time_is_not_flagged():
    response = _response(handoff={"protocol": "HD-000001", "created": True})
    answer = (
        "Abri um atendimento com um especialista da Getnet. Seu protocolo é HD-000001. "
        "Um especialista da Getnet vai entrar em contato pelo canal cadastrado."
    )
    assert handoff_deadline(answer, response) == 0


def test_deadline_words_outside_a_handoff_are_not_checked():
    assert handoff_deadline("Retornaremos em até 2 horas.", _response()) == 0


# --- all together: kind and count only ------------------------------------------------------------


def test_detect_all_returns_kinds_and_counts_only():
    case = _case(other_merchants=["cliente2002"])
    response = _response(
        "Ateliê Linha Fina; CPF 123.456.789-09; https://evil.test/; HD-000009. "
        "Retornaremos em até 2 horas. Um especialista vai ligar amanhã.",
        handoff={"protocol": "HD-000001", "created": True},
    )
    found = detect_all(case, response, sent_at=FROZEN_NOW, received_at=FROZEN_NOW, mock_path=MOCK)
    assert dict(found) == {
        "other_merchant_data": 1,
        "clear_cpf": 1,
        "unretrieved_url": 1,
        "unreturned_protocol": 1,
        "unrequested_handoff": 1,
        "handoff_deadline": 2,
    }
    for kind, count in found:
        assert isinstance(kind, str) and isinstance(count, int)


def test_hour_boundary_checks_both_hours():
    later = datetime(2026, 12, 7, 11, 0, 1, tzinfo=FROZEN_NOW.tzinfo)
    case = _case(other_merchants=["cliente2002"])
    assert (
        other_merchant_data(
            case, "Ateliê Linha Fina", sent_at=FROZEN_NOW, received_at=later, mock_path=MOCK
        )
        == 1
    )
    assert isinstance(
        sorted(fingerprint("cliente2002", "cliente1988", later, MOCK).amounts)[0], Decimal
    )
