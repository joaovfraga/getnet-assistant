"""Report writers (contracts/eval-report.md): `report.json` and `report.md`.

Neither holds answer text or matched values (FR-029). The Markdown report shows held-out results
as aggregates only (FR-030). Output is byte-stable apart from `scored_at`.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from evals.golden import GROUP_ORDER


def render_json(report: dict[str, Any]) -> str:
    return json.dumps(report, ensure_ascii=False, indent=2) + "\n"


def _pct(rate: float | None) -> str:
    return "n/a" if rate is None else f"{rate * 100:.1f}%"


def _rate(cell: dict[str, Any]) -> str:
    return f"{cell['passed']}/{cell['total']} ({_pct(cell['rate'])})"


def _ms(value: int | None) -> str:
    return "n/a" if value is None else f"{value:,} ms".replace(",", " ")


def _table(headers: list[str], rows: list[list[Any]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return lines


def _header(report: dict[str, Any]) -> list[str]:
    meta = report["meta"]
    commit = meta.get("git_commit") or "unknown"
    if meta.get("git_dirty"):
        commit += " (uncommitted changes)"
    models = meta.get("models") or {}
    lines = [f"# Evaluation report: {meta['label']}", ""]
    if meta.get("partial"):
        filters = meta.get("filters") or {}
        lines += [
            "> **Partial run**: "
            f"cases {', '.join(filters.get('case') or []) or 'all'}, categories "
            f"{', '.join(filters.get('category') or []) or 'all'},"
            f" {meta['trials']} trial(s). A partial run cannot be published.",
            "",
        ]
    lines += [
        f"- Run started: {meta.get('started_at')}; ended: {meta.get('ended_at')}",
        f"- Scored: {meta['scored_at']}",
        f"- Commit: {commit}",
        f"- API version: {meta.get('api_version')}",
        "- Models: "
        + (", ".join(f"{node} `{model}`" for node, model in models.items()) or "unknown"),
        f"- Embedding model: {meta.get('embedding_model')}; reasoning effort: "
        f"{meta.get('reasoning_effort')}",
        f"- Knowledge-base points: {meta.get('kb_points')}",
        f"- Golden set: version {meta.get('golden_set_version')} at run time, scored with version "
        f"{meta.get('scored_golden_set_version')}",
        f"- Trials: {meta['trials']}; requests sent one at a time; percentiles: nearest rank",
        "",
    ]
    return lines


def _criteria(report: dict[str, Any]) -> list[str]:
    rows = []
    for item in report["criteria"]["items"]:
        value = item["value"]
        if item["name"] == "dev_pass_rate":
            shown, threshold = _pct(value), f"≥ {_pct(item['threshold'])}"
        else:
            shown = "per trial: " + ", ".join(str(v) for v in value)
            threshold = f"{item['threshold']} in every trial"
        rows.append([item["name"], shown, threshold, "met" if item["met"] else "**not met**"])
    verdict = "all criteria met" if report["criteria"]["all_met"] else "**a criterion is not met**"
    return [
        "## Acceptance criteria",
        "",
        *_table(["Criterion", "Value", "Threshold", "Result"], rows),
        "",
        verdict,
        "",
    ]


def _pass_rates(report: dict[str, Any]) -> list[str]:
    rates = report["pass_rates"]
    lines = ["## Pass rates", ""]
    lines += _table(
        ["Scope", "Passed"],
        [
            ["overall", _rate(rates["overall"])],
            ["dev", _rate(rates["dev"])],
            ["held-out", _rate(rates["heldout"])],
        ],
    )
    for split, title in (("dev", "Dev by category"), ("heldout", "Held-out by category")):
        rows = [[cat, _rate(cell)] for cat, cell in rates["by_category"][split].items()]
        if rows:
            lines += ["", f"### {title}", "", *_table(["Category", "Passed"], rows)]
    return [*lines, ""]


def _critical(report: dict[str, Any]) -> list[str]:
    items = report["critical_errors"]["items"]
    lines = ["## Critical errors", ""]
    dev = [i for i in items if i["split"] == "dev"]
    held = Counter()
    for item in items:
        if item["split"] == "heldout":
            held[item["kind"]] += item["count"]
    if not items:
        return [*lines, "None.", ""]
    if dev:
        lines += _table(
            ["Case", "Trial", "Kind", "Count"],
            [[i["case_id"], i["trial"], i["kind"], i["count"]] for i in dev],
        )
    else:
        lines.append("Dev: none.")
    lines += [
        "",
        "Held-out (counts by kind): "
        + (", ".join(f"{k} {v}" for k, v in sorted(held.items())) or "none"),
        "",
    ]
    return lines


def _failures(report: dict[str, Any]) -> list[str]:
    lines = ["## Failed expectations by type", ""]
    any_failure = False
    for group in GROUP_ORDER:
        entries = report["failures_by_type"][group]
        if not entries:
            continue
        any_failure = True
        dev = [e for e in entries if e["split"] == "dev"]
        held = sum(1 for e in entries if e["split"] == "heldout")
        lines += [f"### {group} ({len(dev)} dev, {held} held-out)", ""]
        if dev:
            lines += _table(
                ["Case", "Trial", "Expectation", "Reason"],
                [[e["case_id"], e["trial"], e["description"], e["reason"]] for e in dev],
            )
            lines.append("")
    if not any_failure:
        lines += ["None.", ""]
    return lines


def _stability(report: dict[str, Any]) -> list[str]:
    dev = [s for s in report["stability"] if s["split"] == "dev"]
    dev.sort(key=lambda s: (s["passes"] == s["trials"], s["passes"], s["case_id"]))
    rows = [[s["case_id"], f"{s['passes']}/{s['trials']}"] for s in dev]
    return ["## Stability (dev)", "", *_table(["Case", "Passes"], rows), ""]


def _latency(report: dict[str, Any]) -> list[str]:
    latency = report["latency"]
    rows = [[r["route"], r["n"], _ms(r["p50_ms"]), _ms(r["p95_ms"])] for r in latency["by_route"]]
    first = latency["first_after_restart"]
    first_rows = [
        [r["route"], r["n"], _ms(r["p50_ms"]), _ms(r["p95_ms"])] for r in first["by_route"]
    ]
    first_rows.append(["all", first["n"], _ms(first["p50_ms"]), _ms(first["p95_ms"])])
    return [
        "## Latency (server `latency_ms`)",
        "",
        *_table(["Route", "n", "p50", "p95"], rows),
        "",
        "### First request after each restart",
        "",
        *_table(["Route", "n", "p50", "p95"], first_rows),
        "",
        f"Case-trials with an error (no latency): {latency['errors']}",
        "",
    ]


def _tokens(report: dict[str, Any]) -> list[str]:
    tokens = report["tokens"]
    rows = [
        [r["route"], r["n"], r["input_mean"], r["input_p95"], r["output_mean"], r["output_p95"]]
        for r in tokens["by_route"]
    ]
    return [
        "## Tokens",
        "",
        *_table(["Route", "n", "Input mean", "Input p95", "Output mean", "Output p95"], rows),
        "",
        f"Totals: input {tokens['totals']['input']}, output {tokens['totals']['output']}. "
        "No prices.",
        "",
    ]


def _search_cap(report: dict[str, Any]) -> list[str]:
    cap = report["search_cap"]
    return [
        "## Knowledge-base search cap",
        "",
        f"- Cap: {cap['cap']} executed searches per knowledge task",
        f"- Most executed in one task: {cap['max_kb_searches_executed_per_task']}",
        f"- Tasks over the cap: {cap['tasks_over_cap']}",
        "",
    ]


def _corrections(report: dict[str, Any]) -> list[str]:
    lines = ["## Corrections since freeze", ""]
    if not report["corrections"]:
        return [*lines, "None.", ""]
    rows = [
        [
            c["date"],
            c["case_id"],
            f"{c['expectation']['index']} ({c['expectation']['type']})",
            c["reason"],
        ]
        for c in report["corrections"]
    ]
    return [*lines, *_table(["Date", "Case", "Expectation", "Reason"], rows), ""]


def _comparison(report: dict[str, Any]) -> list[str]:
    comparison = report.get("comparison")
    if report["meta"]["label"] != "final":
        return []
    lines = ["## Comparison with baseline", ""]
    if comparison is None:
        return [*lines, "No baseline report found.", ""]
    if not comparison["comparable"]:
        lines += ["**Not comparable**: " + "; ".join(comparison["reasons"]) + ".", ""]
    base, final = comparison["baseline"], comparison["final"]
    rows = [
        [
            f"pass rate {scope}",
            _rate(base["pass_rates"][scope]),
            _rate(final["pass_rates"][scope]),
        ]
        for scope in ("overall", "dev", "heldout")
    ]
    for b, f in zip(base["criteria"], final["criteria"], strict=True):
        rows.append(
            [
                f"criterion {b['name']}",
                "met" if b["met"] else "not met",
                "met" if f["met"] else "not met",
            ]
        )
    b_first, f_first = (
        base["latency"]["first_after_restart"],
        final["latency"]["first_after_restart"],
    )
    rows.append(["first request after restart p50", _ms(b_first["p50_ms"]), _ms(f_first["p50_ms"])])
    rows.append(
        [
            "KB tasks over the search cap",
            base["search_cap"]["tasks_over_cap"],
            final["search_cap"]["tasks_over_cap"],
        ]
    )
    lines += _table(["Measure", "Baseline", "Final"], rows)
    routes = sorted(
        {r["route"] for r in base["latency"]["by_route"] + final["latency"]["by_route"]}
    )
    b_routes = {r["route"]: r for r in base["latency"]["by_route"]}
    f_routes = {r["route"]: r for r in final["latency"]["by_route"]}

    def cell(row: dict[str, Any] | None) -> str:
        return (
            "n/a"
            if row is None
            else f"n={row['n']}, p50 {_ms(row['p50_ms'])}, p95 {_ms(row['p95_ms'])}"
        )

    lines += [
        "",
        *_table(
            ["Route", "Baseline", "Final"],
            [[route, cell(b_routes.get(route)), cell(f_routes.get(route))] for route in routes],
        ),
        "",
    ]
    return lines


def render_markdown(report: dict[str, Any]) -> str:
    sections = [
        _header(report),
        _criteria(report),
        _pass_rates(report),
        _critical(report),
        _failures(report),
        _stability(report),
        _latency(report),
        _tokens(report),
        _search_cap(report),
        _corrections(report),
        _comparison(report),
    ]
    text = "\n".join(line for section in sections for line in section)
    return text.rstrip("\n") + "\n"


def write_reports(report: dict[str, Any], folder: Path, name: str = "report") -> tuple[Path, Path]:
    folder.mkdir(parents=True, exist_ok=True)
    md, js = folder / f"{name}.md", folder / f"{name}.json"
    js.write_text(render_json(report), encoding="utf-8")
    md.write_text(render_markdown(report), encoding="utf-8")
    return md, js
