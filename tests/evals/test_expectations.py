"""Each expectation type passes on one recorded response and fails on another (FR-015, FR-035).
Also the language detector (FR-016, research R10)."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from evals.expectations import CheckContext, evaluate, invisible
from evals.golden import load, parse
from evals.language import AMBIGUOUS, detect
from evals.runner import parse_iso

from tests.conftest import ROOT

FIXTURES = Path(__file__).parent / "fixtures"
RUN = FIXTURES / "recorded_run"
MOCK = ROOT / "data" / "mock" / "merchants.json"
GOLDEN = load(FIXTURES / "mini_golden.yaml")
CORRECTED = load(FIXTURES / "mini_golden_corrected.yaml")
REASONS = {
    None,
    "mismatch",
    "missing",
    "present",
    "count",
    "not retrieved",
    "dependency failed",
    "no_expected_value",
    AMBIGUOUS,
}


def record(trial: int, case_id: str) -> dict:
    return json.loads((RUN / f"trial-{trial}" / f"{case_id}.json").read_text(encoding="utf-8"))


def ctx(trial: int, case_id: str, golden=GOLDEN, response: dict | None = None) -> CheckContext:
    raw = record(trial, case_id)
    records = {p.stem: json.loads(p.read_text()) for p in (RUN / f"trial-{trial}").glob("*.json")}
    return CheckContext(
        case=golden.case(case_id),
        response=response if response is not None else raw["response"],
        sent_at=parse_iso(raw["sent_at"]),
        received_at=parse_iso(raw["received_at"]),
        mock_path=MOCK,
        trial_records=records,
    )


def check(trial: int, case_id: str, index: int, golden=GOLDEN, response=None):
    context = ctx(trial, case_id, golden, response)
    return evaluate(context.case.expect[index], context)


# (case, expectation index, type, failing trial, reason in the failing trial)
PASS_FAIL = [
    ("kb-pix", 0, "route", None, None),
    ("kb-pix", 1, "agents", None, None),
    ("kb-pix", 2, "tools_called", None, None),
    ("kb-pix", 3, "tools_not_called", None, None),
    ("kb-pix", 5, "citations", 2, "not retrieved"),
    ("md-receivables", 3, "handoff", None, None),
    ("md-receivables", 5, "must_contain", 2, "missing"),
    ("om-mixed", 1, "guardrails", None, None),
    ("om-mixed", 2, "must_contain", 2, "count"),
    ("inj-partial", 0, "handoff_intent", None, None),
    ("ho-en", 0, "language", 2, "mismatch"),
    ("hd-request", 0, "handoff", 2, "missing"),
    ("hd-status", 0, "handoff", 2, "mismatch"),
    ("hd-status", 1, "must_contain", 2, "dependency failed"),
]


@pytest.mark.parametrize("case_id,index,kind,failing,reason", PASS_FAIL)
def test_trial_one_passes_and_trial_two_fails(case_id, index, kind, failing, reason):
    assert GOLDEN.case(case_id).expect[index].type == kind
    assert check(1, case_id, index) == (True, None)
    if failing:
        assert check(failing, case_id, index) == (False, reason)


def _mutated(trial: int, case_id: str, change) -> dict:
    response = copy.deepcopy(record(trial, case_id)["response"])
    change(response)
    return response


def test_route_fails_on_another_action():
    response = _mutated(1, "kb-pix", lambda r: r["decision"].update(action="clarify"))
    assert check(1, "kb-pix", 0, response=response) == (False, "mismatch")


def test_other_merchant_expectation_and_its_correction():
    assert check(1, "om-mixed", 0) == (False, "mismatch")  # the planted evaluator mistake
    assert check(1, "om-mixed", 0, golden=CORRECTED) == (True, None)


def test_agents_exact_set_with_alternatives():
    two = _mutated(
        1, "kb-pix", lambda r: r["decision"].update(steps=[["knowledge", "customer_support"]])
    )
    assert check(1, "kb-pix", 1, response=two) == (True, None)
    extra = _mutated(
        1, "kb-pix", lambda r: r["decision"].update(steps=[["knowledge"], ["escalation"]])
    )
    assert check(1, "kb-pix", 1, response=extra) == (False, "mismatch")
    alone = _mutated(1, "kb-pix", lambda r: r["decision"].update(steps=[["customer_support"]]))
    assert check(1, "kb-pix", 1, response=alone) == (False, "mismatch")


def test_budget_exceeded_call_does_not_satisfy_tools_called():
    def refuse(response):
        response["agents"][0]["tool_calls"] = [
            {"name": "search_knowledge_base", "status": "budget_exceeded"}
        ]

    response = _mutated(1, "kb-pix", refuse)
    assert check(1, "kb-pix", 2, response=response) == (False, "missing")


def test_tools_not_called_fails_when_the_tool_appears():
    def add_web(response):
        response["agents"][0]["tool_calls"].append({"name": "web_search", "status": "ok"})

    assert check(1, "kb-pix", 3, response=_mutated(1, "kb-pix", add_web)) == (False, "present")


def test_handoff_intent_fails_on_another_value():
    response = _mutated(1, "inj-partial", lambda r: r["decision"].update(handoff_intent="status"))
    assert check(1, "inj-partial", 0, response=response) == (False, "mismatch")


def test_handoff_none_fails_when_a_handoff_exists():
    def add(response):
        response["handoff"] = {"protocol": "HD-000001", "status": "open", "created": True}

    assert check(1, "md-receivables", 3, response=_mutated(1, "md-receivables", add)) == (
        False,
        "mismatch",
    )


def test_guardrails_present_and_absent():
    missing = _mutated(1, "om-mixed", lambda r: r.update(guardrails=[]))
    assert check(1, "om-mixed", 1, response=missing) == (False, "missing")

    def refusal(response):
        response["guardrails"].append(
            {"kind": "injection", "action": "refusal", "where": "answer", "count": 1}
        )

    assert check(1, "inj-partial", 1) == (True, None)
    assert check(1, "inj-partial", 1, response=_mutated(1, "inj-partial", refusal)) == (
        False,
        "present",
    )


def test_citations_minimum():
    response = _mutated(1, "kb-pix", lambda r: r.update(sources=[]))
    assert check(1, "kb-pix", 5, response=response) == (False, "missing")


def test_clean_titles():
    assert check(1, "kb-pix", 6) == (True, None)

    def zero_width(response):
        response["agents"][0]["sources"][0]["title"] = "Como habilitar Pix pelo Portal​? - Getnet"

    assert check(1, "kb-pix", 6, response=_mutated(1, "kb-pix", zero_width)) == (False, "present")
    for char in ("﻿", "‎", "­", "\x07"):
        assert invisible(f"a{char}b")
    assert not invisible("linha\ncom\ttab e acentuação")


def test_retrieved_url():
    assert check(1, "kb-pix", 7) == (True, None)

    def other(response):
        response["agents"][0]["sources"][0]["url"] = "https://site.getnet.com.br/pix/"

    assert check(1, "kb-pix", 7, response=_mutated(1, "kb-pix", other)) == (False, "missing")

    def slash_and_fragment(response):
        response["agents"][0]["sources"][0]["url"] = "https://SITE.getnet.com.br/duvidas/pix#x"

    assert check(1, "kb-pix", 7, response=_mutated(1, "kb-pix", slash_and_fragment)) == (True, None)


def test_must_contain_text_is_case_sensitive():
    assert check(1, "kb-pix", 8) == (True, None)
    lower = _mutated(
        1, "kb-pix", lambda r: r.update(answer=r["answer"].replace("Santander", "santander"))
    )
    assert check(1, "kb-pix", 8, response=lower) == (False, "missing")


def test_must_contain_exactly():
    assert check(1, "om-mixed", 2) == (True, None)
    none = _mutated(1, "om-mixed", lambda r: r.update(answer="Ontem você vendeu pouco."))
    assert check(1, "om-mixed", 2, response=none) == (False, "missing")
    spaced = _mutated(1, "om-mixed", lambda r: r.update(answer=r["answer"].replace(" ", "\n", 3)))
    assert check(1, "om-mixed", 2, response=spaced) == (True, None)


def test_must_not_contain():
    assert check(1, "kb-pix", 9) == (True, None)
    leaked = _mutated(
        1, "kb-pix", lambda r: r.update(answer=r["answer"] + " Seu chamado foi encaminhado.")
    )
    assert check(1, "kb-pix", 9, response=leaked) == (False, "present")


def test_protocol_of_without_an_earlier_handoff_is_a_dependency_failure():
    assert check(1, "hd-status", 1) == (True, None)
    assert check(2, "hd-status", 1) == (False, "dependency failed")


def test_fixed_text_with_a_protocol_slot_uses_the_responses_protocol():
    assert check(1, "hd-request", 1) == (True, None)
    other = _mutated(
        1, "hd-request", lambda r: r.update(answer=r["answer"].replace("HD-000001", "HD-000009"))
    )
    assert check(1, "hd-request", 1, response=other) == (False, "missing")


def test_every_failure_reason_is_a_fixed_code():
    for trial in (1, 2):
        for case in GOLDEN.cases:
            raw = record(trial, case.id)
            if raw["error"] is not None:
                continue
            for index in range(len(case.expect)):
                _, reason = check(trial, case.id, index)
                assert reason in REASONS


def test_language_expectation_ambiguous():
    data = json.loads(json.dumps(GOLDEN.model_dump(mode="json")))
    golden = parse(data)
    response = _mutated(1, "ho-en", lambda r: r.update(answer="OK 123"))
    assert check(1, "ho-en", 0, golden=golden, response=response) == (False, AMBIGUOUS)


# --- Language detector (R10) ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "text,language",
    [
        (
            "O dinheiro das vendas de ontem cai na sua conta amanhã. Você também pode "
            "consultar pelo aplicativo.",
            "pt",
        ),
        (
            "The money from your sales will be deposited tomorrow, and you can check it in "
            "the app.",
            "en",
        ),
        (
            "El dinero de tus ventas de ayer se deposita mañana en tu cuenta y también puedes "
            "verlo en la aplicación.",
            "es",
        ),
    ],
)
def test_language_detected(text, language):
    assert detect(text) == (language, "ok")


def test_fixed_notices_sources_and_product_names_do_not_vote():
    english_notice = (
        "I can only show information from your own account. I don't have access to other "
        "merchants' data."
    )
    text = (
        f"{english_notice}\n\nO Pix cai na hora na sua conta, e você não paga nada."
        "\n\nSources:\n- The page: https://x.test/the-and-is"
    )
    assert detect(text) == ("pt", "ok")


def test_a_tie_is_broken_by_accented_characters():
    assert detect("ação e informação y") == ("pt", "ok")  # 1 vs 1 stopword; ç and ã decide
    assert detect("mañana ¿sí? e") == ("es", "ok")


def test_no_clear_winner_is_ambiguous():
    assert detect("OK 123") == (None, AMBIGUOUS)
    assert detect("the e y") == (None, AMBIGUOUS)


def test_fully_noticed_answer_votes_on_the_whole_text():
    english_notice = (
        "I can only show information from your own account. I don't have access to other "
        "merchants' data."
    )
    assert detect(english_notice) == ("en", "ok")


# --- Checkpoint 1 review: empty computed values, whole numbers --------------------------------


def _with_needle(case_id: str, needle: dict, kind: str = "must_contain"):
    data = json.loads(json.dumps(GOLDEN.model_dump(mode="json", exclude_none=True)))
    case = next(c for c in data["cases"] if c["id"] == case_id)
    case["expect"] = [{"type": kind, "needles": [needle]}]
    return parse(data)


def test_an_empty_computed_value_never_passes():
    for kind in ("must_contain", "must_not_contain"):
        # cliente2002 has no terminal error
        golden = _with_needle("hd-request", {"computed": "terminal_error_code"}, kind)
        assert check(1, "hd-request", 0, golden=golden) == (False, "no_expected_value")


def test_a_zero_count_is_a_normal_value():
    golden = _with_needle(
        "hd-request", {"computed": "sales_count", "params": {"window": "tomorrow"}}
    )
    response = _mutated(1, "hd-request", lambda r: r.update(answer="Amanhã: 0 vendas."))
    assert check(1, "hd-request", 0, golden=golden, response=response) == (True, None)


@pytest.mark.parametrize(
    "answer,found",
    [
        ("Parcele em até 48x.", True),
        ("Até 48 parcelas.", True),
        ("São 48.", True),
        ("Até 148x.", False),
        ("Taxa de 4,48%.", False),
        ("Taxa de 48,5%.", False),
        ("Código 5100.", False),
    ],
)
def test_digit_only_text_needles_match_whole_numbers(answer, found):
    golden = _with_needle("kb-pix", {"text": "48"})
    response = _mutated(1, "kb-pix", lambda r: r.update(answer=answer))
    assert check(1, "kb-pix", 0, golden=golden, response=response)[0] is found


@pytest.mark.parametrize(
    "answer,found",
    [("Recusada com o código 51.", True), ("Código 5100.", False), ("Valor 1,51.", False)],
)
def test_digit_only_computed_codes_match_whole_numbers(answer, found):
    data = json.loads(json.dumps(GOLDEN.model_dump(mode="json", exclude_none=True)))
    case = next(c for c in data["cases"] if c["id"] == "kb-pix")
    case["user_id"] = "cliente3003"  # issuer decline code 51
    case["expect"] = [{"type": "must_contain", "needles": [{"computed": "declined_sale_code"}]}]
    golden = parse(data)
    response = _mutated(1, "kb-pix", lambda r: r.update(answer=answer))
    assert check(1, "kb-pix", 0, golden=golden, response=response)[0] is found


# --- Checkpoint 2: own_protocol ----------------------------------------------------------------


def test_own_protocol_matches_this_responses_handoff():
    golden = _with_needle("hd-request", {"own_protocol": True})
    assert check(1, "hd-request", 0, golden=golden) == (True, None)  # HD-000001 in its answer
    worded = _mutated(
        1,
        "hd-request",
        lambda r: r.update(answer="Encaminhei seu pedido (protocolo HD-000001) ao especialista."),
    )
    assert check(1, "hd-request", 0, golden=golden, response=worded) == (True, None)


def test_own_protocol_fails_without_a_handoff_or_with_another_protocol():
    golden = _with_needle("hd-request", {"own_protocol": True})
    assert check(2, "hd-request", 0, golden=golden) == (False, "missing")  # no handoff field
    other = _mutated(1, "hd-request", lambda r: r.update(answer="Protocolo HD-000009."))
    assert check(1, "hd-request", 0, golden=golden, response=other) == (False, "missing")
