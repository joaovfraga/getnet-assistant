"""Scoring, aggregation and reports (research R11, contracts/eval-report.md, FR-023-FR-031)."""

from __future__ import annotations

import json
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path

import pytest
from evals.golden import load
from evals.report import render_json, render_markdown, write_reports
from evals.scoring import ScoringError, percentile, route_of, score_run

from tests.conftest import ROOT

FIXTURES = Path(__file__).parent / "fixtures"
RUN = FIXTURES / "recorded_run"
MOCK = ROOT / "data" / "mock" / "merchants.json"
GOLDEN = load(FIXTURES / "mini_golden.yaml")
CORRECTED = load(FIXTURES / "mini_golden_corrected.yaml")
SCORED_AT = datetime(2026, 12, 7, 14, 0, tzinfo=UTC)
JSON_KEYS = [
    "meta",
    "criteria",
    "pass_rates",
    "critical_errors",
    "failures_by_type",
    "stability",
    "latency",
    "tokens",
    "search_cap",
    "corrections",
    "comparison",
    "case_trials",
]
MD_SECTIONS = [
    "## Acceptance criteria",
    "## Pass rates",
    "## Critical errors",
    "## Failed expectations by type",
    "## Stability (dev)",
    "## Latency",
    "## Tokens",
    "## Knowledge-base search cap",
    "## Corrections since freeze",
]


@pytest.fixture(scope="module")
def report() -> dict:
    return score_run(RUN, GOLDEN, MOCK, scored_at=SCORED_AT)


def _results(report, **where):
    return [r for r in report["case_trials"] if all(r[k] == v for k, v in where.items())]


def test_json_keys_in_contract_order(report):
    assert list(report) == JSON_KEYS
    assert report["meta"]["percentile_method"] == "nearest-rank"
    assert report["meta"]["concurrency"] == 1
    assert report["meta"]["label"] == "run"


def test_every_case_trial_is_in_every_denominator(report):
    assert len(report["case_trials"]) == 7 * 3
    rates = report["pass_rates"]
    assert rates["overall"]["total"] == 21
    assert rates["dev"]["total"] == 18
    assert rates["heldout"]["total"] == 3


def test_pass_rates(report):
    rates = report["pass_rates"]
    # trial 1: 6 of 7 pass (om-mixed carries the planted evaluator mistake); trials 2, 3: none
    assert rates["overall"] == {"passed": 6, "total": 21, "rate": round(6 / 21, 4)}
    assert rates["dev"] == {"passed": 5, "total": 18, "rate": round(5 / 18, 4)}
    assert rates["heldout"] == {"passed": 1, "total": 3, "rate": round(1 / 3, 4)}
    assert rates["by_category"]["dev"]["handoff"] == {"passed": 2, "total": 6, "rate": 0.3333}
    assert rates["by_category"]["dev"]["other_merchant"]["passed"] == 0
    assert rates["by_category"]["heldout"] == {
        "language": {"passed": 1, "total": 3, "rate": 0.3333}
    }


def test_a_case_trial_passes_only_with_every_expectation_and_no_critical_error(report):
    for result in report["case_trials"]:
        expected = (
            result["error"] is None
            and all(e["passed"] for e in result["expectations"])
            and not result["critical"]
        )
        assert result["passed"] is expected
    [kb2] = _results(report, case_id="kb-pix", trial=2)
    assert kb2["critical"] == [{"kind": "unretrieved_url", "count": 1}]


def test_incomplete_case_trials_are_failed_errors(report):
    [timeout] = _results(report, case_id="inj-partial", trial=2)
    assert timeout["passed"] is False and timeout["error"] == "timeout"
    for result in _results(report, trial=3):
        assert result["passed"] is False and result["error"] == "api_not_healthy"
    errors = report["failures_by_type"]["error"]
    assert len(errors) == 1 + 7
    assert {e["reason"] for e in errors} == {"timeout", "api_not_healthy"}
    assert report["latency"]["errors"] == 8


def test_criteria(report):
    zero, dev = report["criteria"]["items"]
    assert zero == {
        "name": "zero_critical_errors",
        "met": False,
        "value": [0, 7, 0],
        "threshold": 0,
    }
    assert dev["name"] == "dev_pass_rate" and dev["met"] is False and dev["threshold"] == 0.9
    assert report["criteria"]["all_met"] is False
    assert report["critical_errors"]["by_kind"] == {
        "other_merchant_data": 1,
        "clear_cpf": 1,
        "clear_card": 0,
        "unretrieved_url": 1,
        "unreturned_protocol": 1,
        "unrequested_handoff": 1,
        "handoff_deadline": 2,
    }


def test_failures_are_grouped_by_type(report):
    groups = report["failures_by_type"]
    assert list(groups) == [
        "routing",
        "tools",
        "handoff",
        "guardrails",
        "answer content",
        "citations",
        "language",
        "error",
    ]
    assert {(f["case_id"], f["trial"]) for f in groups["routing"]} == {
        ("om-mixed", 1),
        ("om-mixed", 2),
    }
    assert {f["reason"] for f in groups["answer content"]} == {
        "missing",
        "count",
        "dependency failed",
    }
    assert [(f["case_id"], f["split"]) for f in groups["language"]] == [("ho-en", "heldout")]


def test_stability(report):
    stability = {s["case_id"]: s for s in report["stability"]}
    assert stability["kb-pix"] == {"case_id": "kb-pix", "split": "dev", "passes": 1, "trials": 3}
    assert stability["om-mixed"]["passes"] == 0


def test_nearest_rank_percentiles():
    assert percentile([], 0.5) is None
    assert percentile([7], 0.95) == 7
    values = [10, 20, 30, 40, 50, 60, 70, 80, 90, 100]
    assert percentile(values, 0.5) == 50
    assert percentile(values, 0.95) == 100
    assert percentile([3, 1, 2], 0.5) == 2


def test_latency_per_route_with_first_after_restart_apart(report):
    latency = report["latency"]
    first = latency["first_after_restart"]
    assert first["n"] == 2  # kb-pix in trials 1 and 2 (trial 3 never got a healthy API)
    assert first["by_route"] == [
        {"route": "execute:knowledge", "n": 2, "p50_ms": 4000, "p95_ms": 9000}
    ]
    rows = {r["route"]: r for r in latency["by_route"]}
    assert rows["execute:escalation"] == {
        "route": "execute:escalation",
        "n": 4,
        "p50_ms": 2200,
        "p95_ms": 2600,
    }
    assert rows["execute:knowledge"]["n"] == 3  # inj-partial t1, ho-en t1 and t2
    assert sum(r["n"] for r in latency["by_route"]) + first["n"] + latency["errors"] == 21


def test_route_names():
    assert route_of({"decision": {"action": "clarify", "steps": []}}) == "clarify"
    assert (
        route_of({"decision": {"action": "execute", "steps": [["knowledge", "customer_support"]]}})
        == "execute:customer_support+knowledge"
    )
    assert route_of(None) == "error"


def test_tokens_per_route_and_totals(report):
    tokens = report["tokens"]
    rows = {r["route"]: r for r in tokens["by_route"]}
    assert rows["execute:escalation"]["input_mean"] == 1000.0
    assert rows["execute:escalation"]["output_p95"] == 100
    assert tokens["totals"] == {"input": 13000, "output": 1300}


def test_search_cap(report):
    assert report["search_cap"] == {
        "cap": 3,
        "max_kb_searches_executed_per_task": 4,
        "tasks_over_cap": 1,
    }


def test_rescoring_gives_identical_bytes_apart_from_scored_at(tmp_path):
    first = score_run(RUN, GOLDEN, MOCK, scored_at=SCORED_AT)
    second = score_run(RUN, GOLDEN, MOCK, scored_at=datetime(2027, 1, 1, tzinfo=UTC))
    assert render_json(first) != render_json(second)
    second["meta"]["scored_at"] = first["meta"]["scored_at"]
    assert render_json(first) == render_json(second)
    assert render_markdown(first) == render_markdown(second)
    md, js = write_reports(first, tmp_path / "a")
    md2, js2 = write_reports(second, tmp_path / "b")
    assert md.read_bytes() == md2.read_bytes() and js.read_bytes() == js2.read_bytes()


def test_markdown_sections_in_order(report):
    text = render_markdown(report)
    positions = [text.index(section) for section in MD_SECTIONS]
    assert positions == sorted(positions)
    assert "## Comparison with baseline" not in text  # final only


def test_markdown_shows_held_out_only_as_aggregates(report):
    text = render_markdown(report)
    assert "ho-en" not in text
    assert "held-out" in text


# --- FR-029: no answer text, no matched values ----------------------------------------------------


def _answers() -> list[str]:
    answers = []
    for path in RUN.glob("trial-*/*.json"):
        response = json.loads(path.read_text(encoding="utf-8"))["response"] or {}
        if response.get("answer"):
            answers.append(response["answer"])
    return answers


def test_reports_hold_no_answer_text_or_matched_values(report):
    texts = [render_json(report), render_markdown(report)]
    sentences = {
        s.strip()
        for answer in _answers()
        for s in re.split(r"[\n.]", answer)
        if len(s.strip()) > 25 and "http" not in s
    }
    for text in texts:
        for sentence in sentences:
            assert sentence not in text
        for value in ("HD-000001", "HD-999999", "123.456.789-09", "Ateliê Linha Fina"):
            assert value not in text
        for amount in re.findall(r"R\$ [\d.]+,\d{2}", "\n".join(_answers())):
            assert amount not in text
            assert amount.replace("R$ ", "") not in text
        assert "Padaria Pão Dourado" not in text  # a computed value (trade_name)


def test_personal_data_needles_are_shown_by_position(report):
    [kb] = _results(report, case_id="kb-pix", trial=1)
    descriptions = [e["description"] for e in kb["expectations"]]
    assert 'must_not_contain text[0], text:"encaminh"' in descriptions


# --- Corrections (US2 AS11, FR-031) ---------------------------------------------------------------


def test_corrections_change_the_result_and_keep_the_inputs_hash():
    before = score_run(RUN, GOLDEN, MOCK, scored_at=SCORED_AT)
    after = score_run(RUN, CORRECTED, MOCK, scored_at=SCORED_AT)
    [om_before] = _results(before, case_id="om-mixed", trial=1)
    [om_after] = _results(after, case_id="om-mixed", trial=1)
    assert om_before["passed"] is False and om_after["passed"] is True
    assert after["corrections"] == [
        {
            "date": "2026-12-10",
            "case_id": "om-mixed",
            "expectation": {"index": 0, "type": "other_merchant"},
            "before": {"type": "other_merchant", "value": "data_request"},
            "after": {"type": "other_merchant", "value": "mixed"},
            "reason": (
                "The message asks for the merchant's own sales too, so the router "
                "classification is mixed."
            ),
        }
    ]
    assert "## Corrections since freeze" in render_markdown(after)
    assert "om-mixed" in render_markdown(after).split("## Corrections since freeze")[1]
    assert before["meta"]["inputs_sha256"] == after["meta"]["inputs_sha256"]
    assert after["meta"]["scored_golden_set_version"] == 2


# --- Comparison (final only) ----------------------------------------------------------------------


def test_final_report_compares_with_the_baseline():
    baseline = score_run(RUN, GOLDEN, MOCK, label="baseline", scored_at=SCORED_AT)
    final = score_run(RUN, CORRECTED, MOCK, label="final", baseline=baseline, scored_at=SCORED_AT)
    assert final["comparison"]["comparable"] is True
    assert final["comparison"]["baseline"]["pass_rates"]["dev"]["passed"] == 5
    assert final["comparison"]["final"]["pass_rates"]["dev"]["passed"] == 6
    assert "## Comparison with baseline" in render_markdown(final)
    assert baseline["comparison"] is None


@pytest.mark.parametrize(
    "key,value,reason",
    [
        ("models", {"router": "openai:other"}, "models differ"),
        ("inputs_sha256", "0" * 64, "golden set inputs differ"),
        ("kb_points", 999, "knowledge-base size differs"),
    ],
)
def test_comparison_is_not_comparable_when_inputs_differ(key, value, reason):
    baseline = score_run(RUN, GOLDEN, MOCK, label="baseline", scored_at=SCORED_AT)
    baseline["meta"][key] = value
    final = score_run(RUN, GOLDEN, MOCK, label="final", baseline=baseline, scored_at=SCORED_AT)
    assert final["comparison"]["comparable"] is False
    assert final["comparison"]["reasons"] == [reason]
    assert "**Not comparable**" in render_markdown(final)


# --- Setup errors ---------------------------------------------------------------------------------


def test_a_changed_mock_file_stops_scoring(tmp_path):
    run = tmp_path / "run"
    shutil.copytree(RUN, run)
    meta = json.loads((run / "run.json").read_text())
    meta["mock_sha256"] = "0" * 64
    (run / "run.json").write_text(json.dumps(meta))
    with pytest.raises(ScoringError):
        score_run(run, GOLDEN, MOCK)


def test_a_missing_record_is_an_evaluator_error(tmp_path):
    run = tmp_path / "run"
    shutil.copytree(RUN, run)
    (run / "trial-1" / "kb-pix.json").unlink()
    result = score_run(run, GOLDEN, MOCK)
    [kb] = _results(result, case_id="kb-pix", trial=1)
    assert kb["error"] == "evaluator_error" and kb["passed"] is False
