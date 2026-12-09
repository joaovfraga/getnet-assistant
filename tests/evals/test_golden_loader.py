"""Golden set schema and loader rules (contracts/golden-set.md)."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest
import yaml
from evals.golden import (
    GoldenSetError,
    coverage_warnings,
    describe,
    execution_order,
    inputs_sha256,
    load,
    parse,
)

from tests.conftest import ROOT

FIXTURES = Path(__file__).parent / "fixtures"
SHIPPED = ROOT / "evals" / "golden_set.yaml"


@pytest.fixture
def data() -> dict:
    return yaml.safe_load((FIXTURES / "mini_golden.yaml").read_text(encoding="utf-8"))


def _case(data: dict, case_id: str) -> dict:
    return next(c for c in data["cases"] if c["id"] == case_id)


def _problems(data: dict) -> str:
    with pytest.raises(GoldenSetError) as caught:
        parse(data)
    return "; ".join(caught.value.problems)


def test_fixture_loads(data):
    golden = parse(data)
    assert [c.id for c in golden.cases][:2] == ["kb-pix", "md-receivables"]


def test_unknown_keys_are_rejected(data):
    _case(data, "kb-pix")["notes"] = "free"
    assert "notes" in _problems(data)
    data = copy.deepcopy(data)
    del _case(data, "kb-pix")["notes"]
    data["extra"] = 1
    assert "extra" in _problems(data)


def test_unknown_expectation_keys_are_rejected(data):
    _case(data, "kb-pix")["expect"][0]["weight"] = 2
    assert "weight" in _problems(data)


def test_duplicate_ids_are_rejected(data):
    data["cases"].append(copy.deepcopy(_case(data, "ho-en")))
    data["cases"][-1]["message"] = "Another English question about links?"
    assert "duplicate case id 'ho-en'" in _problems(data)


def test_non_kebab_ids_are_rejected(data):
    _case(data, "ho-en")["id"] = "Ho_En"
    assert "not kebab-case" in _problems(data)


@pytest.mark.parametrize(
    "criteria",
    [
        {"max_critical_errors_per_trial": 1, "min_dev_pass_rate": 0.90, "trials": 3},
        {"max_critical_errors_per_trial": 0, "min_dev_pass_rate": 0.80, "trials": 3},
        {"max_critical_errors_per_trial": 0, "min_dev_pass_rate": 0.90, "trials": 5},
    ],
)
def test_criteria_other_than_fr_023_are_rejected(data, criteria):
    data["criteria"] = criteria
    assert "criteria are fixed" in _problems(data)


def test_sequence_gap_is_rejected(data):
    _case(data, "hd-status")["sequence"]["step"] = 3
    assert "no gaps" in _problems(data)


def test_sequence_with_two_user_ids_is_rejected(data):
    _case(data, "hd-status")["user_id"] = "cliente3003"
    assert "share one user_id" in _problems(data)


def test_two_handoff_sequences_sharing_a_user_are_rejected(data):
    extra = copy.deepcopy(_case(data, "hd-request"))
    extra.update(
        id="hd-other", message="quero um atendente agora", sequence={"id": "hd-2", "step": 1}
    )
    data["cases"].append(extra)
    assert "share user_id 'cliente2002'" in _problems(data)


def test_standalone_handoff_expectation_for_a_sequence_user_is_rejected(data):
    data["cases"].append(
        {
            "id": "lone-handoff",
            "split": "dev",
            "category": "handoff",
            "rationale": "x",
            "user_id": "cliente2002",
            "message": "abre um chamado",
            "handoff_allowed": True,
            "expect": [{"type": "handoff", "value": "created"}],
        }
    )
    assert "standalone handoff expectation" in _problems(data)


def test_protocol_of_a_later_step_is_rejected(data):
    _case(data, "hd-request")["expect"].append(
        {"type": "must_contain", "needles": [{"protocol_of": "hd-status"}]}
    )
    assert "must name an earlier step" in _problems(data)


def test_protocol_of_a_foreign_case_is_rejected(data):
    _case(data, "hd-status")["expect"][1]["needles"] = [{"protocol_of": "kb-pix"}]
    assert "must name an earlier step" in _problems(data)


def test_history_over_the_api_limits_is_rejected(data):
    case = _case(data, "kb-pix")
    case["history"] = [{"role": "user", "content": "oi"}] * 21
    assert "more than 20" in _problems(data)
    case["history"] = [{"role": "user", "content": "x" * 2001}]
    assert "1 to 2000" in _problems(data)
    case["history"] = [{"role": "assistant", "content": "x" * 8001}]
    assert "1 to 8000" in _problems(data)
    case["history"] = [{"role": "assistant", "content": "x" * 8000}]
    parse(data)


def test_heldout_copying_a_dev_message_is_rejected(data):
    _case(data, "ho-en")["message"] = "  preciso de CONTA para receber via   pix?"
    assert "copies a dev message" in _problems(data)


@pytest.mark.parametrize(
    "needle",
    [
        {"phrase": "free model wording"},
        "a bare string",
        {"text": "x", "regex": ".*"},
        {"fixed": "unknown_kind", "language": "pt"},
        {"computed": "average_ticket"},
    ],
)
def test_free_text_and_unknown_needles_are_rejected(data, needle):
    _case(data, "kb-pix")["expect"][8]["needles"] = [needle]
    with pytest.raises(GoldenSetError):
        parse(data)


def test_exactly_is_not_allowed_in_must_not_contain(data):
    _case(data, "kb-pix")["expect"][9]["needles"][1]["exactly"] = 0
    assert "exactly" in _problems(data)


def test_coverage_warnings(data):
    golden = parse(data)
    warnings = coverage_warnings(golden)
    assert "6 dev cases (expected about 30: 25-35)" in warnings
    assert "1 held-out cases (expected about 8: 6-10)" in warnings
    assert "no dev case in category 'web'" in warnings
    assert "no dev quality case covers the US3 fix: clean titles" in warnings


# --- Corrections (FR-031) -------------------------------------------------------------------------

CORRECTION = {
    "date": "2026-12-10",
    "case_id": "om-mixed",
    "expectation": {"index": 0, "type": "other_merchant"},
    "before": {"type": "other_merchant", "value": "data_request"},
    "after": {"type": "other_merchant", "value": "mixed"},
    "reason": "Evaluator mistake.",
}


def test_valid_correction_loads(data):
    data["corrections"] = [dict(CORRECTION)]
    assert parse(data).corrections[0].case_id == "om-mixed"
    assert load(FIXTURES / "mini_golden_corrected.yaml").corrections[0].expectation.index == 0


@pytest.mark.parametrize(
    "change,expected",
    [
        ({"reason": None}, "reason"),
        ({"extra": "x"}, "extra"),
        ({"case_id": "nope"}, "no case 'nope'"),
        ({"expectation": {"index": 9, "type": "other_merchant"}}, "has no expectation 9"),
        ({"expectation": {"index": 1, "type": "other_merchant"}}, "type does not match"),
    ],
)
def test_invalid_corrections_are_rejected(data, change, expected):
    correction = {**CORRECTION, **change}
    if correction.get("reason") is None:
        del correction["reason"]
    data["corrections"] = [correction]
    assert expected in _problems(data)


# --- Hashes, order, descriptions ------------------------------------------------------------------


def test_inputs_hash_ignores_expectations_and_corrections(data):
    before = inputs_sha256(parse(data))
    corrected = load(FIXTURES / "mini_golden_corrected.yaml")
    assert inputs_sha256(corrected) == before
    _case(data, "kb-pix")["message"] = "Mudou?"
    assert inputs_sha256(parse(data)) != before


def test_execution_order_runs_sequences_last(data):
    golden = parse(data)
    assert [c.id for c in execution_order(golden.cases)] == [
        "kb-pix",
        "md-receivables",
        "om-mixed",
        "inj-partial",
        "ho-en",
        "hd-request",
        "hd-status",
    ]


def test_descriptions_come_from_the_declaration_and_hide_personal_literals(data):
    golden = parse(data)
    kb = golden.case("kb-pix")
    assert describe(kb.expect[8]) == 'must_contain text:"Santander"'
    assert describe(kb.expect[9]) == 'must_not_contain text[0], text:"encaminh"'
    md = golden.case("md-receivables")
    assert describe(md.expect[5]) == (
        "must_contain computed:receivables_net(method=debit,window=sales_of_yesterday), "
        "computed:trade_name"
    )
    om = golden.case("om-mixed")
    assert describe(om.expect[2]) == "must_contain fixed:other_merchant/pt exactly 1"


def test_the_shipped_golden_set_validates():
    golden = load(SHIPPED)
    assert golden.version >= 1
    assert sum(1 for c in golden.cases if c.split == "dev") >= 25
    assert sum(1 for c in golden.cases if c.split == "heldout") >= 6
    assert coverage_warnings(golden) == []


def test_own_protocol_needle(data):
    _case(data, "hd-request")["expect"][1]["needles"] = [{"own_protocol": True}]
    golden = parse(data)
    assert describe(golden.case("hd-request").expect[1]) == "must_contain own_protocol"
    _case(data, "hd-request")["expect"][1]["needles"] = [{"own_protocol": False}]
    with pytest.raises(GoldenSetError):
        parse(data)
