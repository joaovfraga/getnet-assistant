"""Scoring (research R11): a pure function of the run folder, the golden set and the mock file.

No HTTP, no process, no model. The output is sorted and floats are rounded, so scoring twice gives
the same report apart from `meta.scored_at` (SC-005).
"""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from evals.critical import CONTACT_PATTERNS, KINDS, PAST_PATTERNS, TIME_PATTERNS, detect_all
from evals.expectations import CheckContext, evaluate
from evals.golden import GROUP_ORDER, GROUPS, GoldenSet, describe, file_sha256
from evals.runner import iso, parse_iso, read_json

MISSING_RECORD = "evaluator_error"
SEARCH_TOOL = "search_knowledge_base"
SEARCH_CAP = 3
ROUND = 4


class ScoringError(ValueError):
    """A setup problem: the report cannot be computed (exit 2)."""


def percentile(values: list[int], q: float) -> int | None:
    """Nearest rank: `sorted[ceil(q·n) − 1]`."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(q * len(ordered)) - 1)]


def _rate(passed: int, total: int) -> dict[str, Any]:
    return {
        "passed": passed,
        "total": total,
        "rate": round(passed / total, ROUND) if total else None,
    }


def route_of(response: dict[str, Any] | None) -> str:
    decision = (response or {}).get("decision")
    if not isinstance(decision, dict):
        return "error"
    action = decision.get("action")
    if action != "execute":
        return str(action)
    agents = sorted({agent for step in decision.get("steps") or [] for agent in step})
    return "execute:" + "+".join(agents)


def load_run(run_dir: Path) -> tuple[dict[str, Any], dict[int, dict[str, dict[str, Any]]]]:
    meta = read_json(run_dir / "run.json")
    records: dict[int, dict[str, dict[str, Any]]] = {}
    for trial in range(1, int(meta["trials"]) + 1):
        folder = run_dir / f"trial-{trial}"
        records[trial] = {}
        for case_id in meta["case_ids"]:
            path = folder / f"{case_id}.json"
            if path.exists():
                records[trial][case_id] = read_json(path)
    return meta, records


def _score_case_trial(
    case: Any, trial: int, record: dict[str, Any] | None, trial_records: dict, mock_path: Path
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "case_id": case.id,
        "split": case.split,
        "category": case.category,
        "trial": trial,
        "passed": False,
        "expectations": [],
        "critical": [],
        "error": None,
        "route": "error",
        "latency_ms": None,
        "input_tokens": None,
        "output_tokens": None,
        "first_after_restart": bool(record and record.get("first_after_restart")),
    }
    if record is None:
        result["error"] = MISSING_RECORD
        return result
    response = record.get("response")
    if record.get("error") is not None or not isinstance(response, dict):
        result["error"] = record.get("error") or "invalid_json"
        return result
    try:
        sent_at = parse_iso(record["sent_at"])
        received_at = parse_iso(record["received_at"])
        ctx = CheckContext(
            case=case,
            response=response,
            sent_at=sent_at,
            received_at=received_at,
            mock_path=mock_path,
            trial_records=trial_records,
        )
        for expectation in case.expect:
            passed, reason = evaluate(expectation, ctx)
            result["expectations"].append(
                {
                    "type": expectation.type,
                    "description": describe(expectation),
                    "passed": passed,
                    "reason": reason,
                }
            )
        result["critical"] = [
            {"kind": kind, "count": count}
            for kind, count in detect_all(
                case, response, sent_at=sent_at, received_at=received_at, mock_path=mock_path
            )
        ]
        usage = response.get("usage") or {}
        result["route"] = route_of(response)
        result["latency_ms"] = response.get("latency_ms")
        result["input_tokens"] = usage.get("input_tokens")
        result["output_tokens"] = usage.get("output_tokens")
    except Exception:  # an evaluator failure is a failed case-trial (FR-024)
        result.update(expectations=[], critical=[], error="evaluator_error")
        return result
    result["passed"] = all(e["passed"] for e in result["expectations"]) and not result["critical"]
    return result


def _search_cap(meta: dict, records: dict) -> dict[str, Any]:
    most, over = 0, 0
    for trial_records in records.values():
        for record in trial_records.values():
            response = record.get("response") if record.get("error") is None else None
            for agent in (response or {}).get("agents") or []:
                if agent.get("agent") != "knowledge":
                    continue
                executed = sum(
                    1
                    for call in agent.get("tool_calls") or []
                    if call.get("name") == SEARCH_TOOL and call.get("status") != "budget_exceeded"
                )
                most = max(most, executed)
                over += int(executed > SEARCH_CAP)
    return {"cap": SEARCH_CAP, "max_kb_searches_executed_per_task": most, "tasks_over_cap": over}


def _latency(results: list[dict[str, Any]]) -> dict[str, Any]:
    groups: dict[str, list[int]] = defaultdict(list)
    first: dict[str, list[int]] = defaultdict(list)
    errors = 0
    for r in results:
        if r["error"] is not None or r["latency_ms"] is None:
            errors += int(r["error"] is not None)
            continue
        (first if r["first_after_restart"] else groups)[r["route"]].append(int(r["latency_ms"]))

    def row(route: str, values: list[int]) -> dict[str, Any]:
        return {
            "route": route,
            "n": len(values),
            "p50_ms": percentile(values, 0.5),
            "p95_ms": percentile(values, 0.95),
        }

    every_first = [v for values in first.values() for v in values]
    return {
        "by_route": [row(route, groups[route]) for route in sorted(groups)],
        "first_after_restart": {
            "n": len(every_first),
            "p50_ms": percentile(every_first, 0.5),
            "p95_ms": percentile(every_first, 0.95),
            "by_route": [row(route, first[route]) for route in sorted(first)],
        },
        "errors": errors,
    }


def _tokens(results: list[dict[str, Any]]) -> dict[str, Any]:
    groups: dict[str, list[tuple[int, int]]] = defaultdict(list)
    totals = {"input": 0, "output": 0}
    for r in results:
        if r["error"] is not None or r["input_tokens"] is None:
            continue
        pair = (int(r["input_tokens"]), int(r["output_tokens"] or 0))
        groups[r["route"]].append(pair)
        totals["input"] += pair[0]
        totals["output"] += pair[1]
    rows = []
    for route in sorted(groups):
        inputs = [p[0] for p in groups[route]]
        outputs = [p[1] for p in groups[route]]
        rows.append(
            {
                "route": route,
                "n": len(inputs),
                "input_mean": round(sum(inputs) / len(inputs), 1),
                "input_p95": percentile(inputs, 0.95),
                "output_mean": round(sum(outputs) / len(outputs), 1),
                "output_p95": percentile(outputs, 0.95),
            }
        )
    return {"by_route": rows, "totals": totals}


def _comparison(current: dict[str, Any], baseline: dict[str, Any] | None) -> dict[str, Any] | None:
    if baseline is None:
        return None
    reasons = []
    for key, label in (
        ("models", "models differ"),
        ("inputs_sha256", "golden set inputs differ"),
        ("kb_points", "knowledge-base size differs"),
    ):
        if baseline["meta"].get(key) != current["meta"].get(key):
            reasons.append(label)

    def view(report: dict[str, Any]) -> dict[str, Any]:
        return {
            "criteria": [
                {"name": c["name"], "met": c["met"], "value": c["value"]}
                for c in report["criteria"]["items"]
            ],
            "pass_rates": {k: report["pass_rates"][k] for k in ("overall", "dev", "heldout")},
            "latency": report["latency"],
            "search_cap": report["search_cap"],
        }

    return {
        "comparable": not reasons,
        "reasons": reasons,
        "baseline": view(baseline),
        "final": view(current),
    }


def score_run(
    run_dir: Path,
    golden: GoldenSet,
    mock_path: Path,
    *,
    label: str = "run",
    baseline: dict[str, Any] | None = None,
    scored_at: datetime | None = None,
) -> dict[str, Any]:
    meta, records = load_run(run_dir)
    if meta.get("mock_sha256") != file_sha256(mock_path):
        raise ScoringError("the mock data file changed since the run (sha256 differs)")
    by_id = {case.id: case for case in golden.cases}
    unknown = [case_id for case_id in meta["case_ids"] if case_id not in by_id]
    if unknown:
        raise ScoringError(f"the run has cases the golden set does not: {', '.join(unknown)}")
    cases = [by_id[case_id] for case_id in meta["case_ids"]]
    trials = int(meta["trials"])

    results = [
        _score_case_trial(case, trial, records[trial].get(case.id), records[trial], mock_path)
        for trial in range(1, trials + 1)
        for case in cases
    ]

    def subset(**where: Any) -> list[dict[str, Any]]:
        return [r for r in results if all(r[k] == v for k, v in where.items())]

    def rate_of(items: list[dict[str, Any]]) -> dict[str, Any]:
        return _rate(sum(1 for r in items if r["passed"]), len(items))

    critical_per_trial = [
        sum(c["count"] for r in subset(trial=t) for c in r["critical"])
        for t in range(1, trials + 1)
    ]
    dev = rate_of(subset(split="dev"))
    threshold = golden.criteria.min_dev_pass_rate
    items = [
        {
            "name": "zero_critical_errors",
            "met": all(count == 0 for count in critical_per_trial),
            "value": critical_per_trial,
            "threshold": golden.criteria.max_critical_errors_per_trial,
        },
        {
            "name": "dev_pass_rate",
            "met": dev["rate"] is not None and dev["rate"] >= threshold,
            "value": dev["rate"],
            "threshold": threshold,
        },
    ]

    categories = sorted({c.category for c in cases})
    critical_rows = [
        {"case_id": r["case_id"], "split": r["split"], "trial": r["trial"], **c}
        for r in results
        for c in r["critical"]
    ]
    by_kind = {kind: 0 for kind in KINDS}
    for row in critical_rows:
        by_kind[row["kind"]] += row["count"]

    failures: dict[str, list[dict[str, Any]]] = {group: [] for group in GROUP_ORDER}
    for r in results:
        if r["error"] is not None:
            failures["error"].append(
                {
                    "case_id": r["case_id"],
                    "split": r["split"],
                    "trial": r["trial"],
                    "type": "error",
                    "description": "incomplete case-trial",
                    "reason": r["error"],
                }
            )
        for e in r["expectations"]:
            if not e["passed"]:
                failures[GROUPS[e["type"]]].append(
                    {
                        "case_id": r["case_id"],
                        "split": r["split"],
                        "trial": r["trial"],
                        "type": e["type"],
                        "description": e["description"],
                        "reason": e["reason"],
                    }
                )

    stability = [
        {
            "case_id": case.id,
            "split": case.split,
            "passes": sum(1 for r in subset(case_id=case.id) if r["passed"]),
            "trials": trials,
        }
        for case in cases
    ]

    report: dict[str, Any] = {
        "meta": {
            **{
                k: meta.get(k)
                for k in (
                    "git_commit",
                    "git_dirty",
                    "api_version",
                    "models",
                    "embedding_model",
                    "reasoning_effort",
                    "kb_points",
                    "golden_set_version",
                    "golden_set_sha256",
                    "inputs_sha256",
                    "mock_sha256",
                    "started_at",
                    "ended_at",
                )
            },
            "scored_at": iso(scored_at or datetime.now(UTC)),
            "scored_golden_set_version": golden.version,
            "trials": trials,
            "partial": bool(meta.get("partial")),
            "filters": meta.get("filters") or {"case": [], "category": []},
            "percentile_method": "nearest-rank",
            "concurrency": 1,
            "label": label,
            "deadline_patterns": {
                "contact": list(CONTACT_PATTERNS),
                "time": list(TIME_PATTERNS),
                "past_removed": list(PAST_PATTERNS),
            },
        },
        "criteria": {"items": items, "all_met": all(i["met"] for i in items)},
        "pass_rates": {
            "overall": rate_of(results),
            "dev": dev,
            "heldout": rate_of(subset(split="heldout")),
            "by_category": {
                split: {
                    category: rate_of(subset(split=split, category=category))
                    for category in categories
                    if subset(split=split, category=category)
                }
                for split in ("dev", "heldout")
            },
        },
        "critical_errors": {"items": critical_rows, "by_kind": by_kind},
        "failures_by_type": failures,
        "stability": stability,
        "latency": _latency(results),
        "tokens": _tokens(results),
        "search_cap": _search_cap(meta, records),
        "corrections": [c.model_dump(mode="json") for c in golden.corrections],
        "comparison": None,
        "case_trials": results,
    }
    if label == "final":
        report["comparison"] = _comparison(report, baseline)
    return report
