"""Evaluator CLI (contracts/eval-cli.md): run, score, publish and validate.

Exit status: 0 reports written and every acceptance criterion met; 1 reports written and a
criterion not met (FR-025); 2 usage, setup or validation error (no report, or not published).
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from evals import expected
from evals.golden import (
    CATEGORIES,
    ComputedNeedle,
    GoldenSet,
    GoldenSetError,
    counts,
    coverage_warnings,
    load,
)
from evals.report import write_reports
from evals.runner import Runner, RunOptions, read_json
from evals.scoring import ScoringError, score_run

ROOT = Path(__file__).resolve().parent.parent
OK, NOT_MET, ERROR = 0, 1, 2


@dataclass
class Paths:
    golden: Path = field(default_factory=lambda: ROOT / "evals" / "golden_set.yaml")
    mock: Path = field(default_factory=lambda: ROOT / "data" / "mock" / "merchants.json")
    runs: Path = field(default_factory=lambda: ROOT / "evals" / "runs")
    reports: Path = field(default_factory=lambda: ROOT / "evals" / "reports")
    root: Path = ROOT


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m evals", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser("run", help="Run the golden set against the live stack.")
    run.add_argument("--case", action="append", default=[], metavar="ID")
    run.add_argument("--category", action="append", default=[], metavar="NAME")
    run.add_argument("--trials", type=int, default=3)
    run.add_argument("--base-url", default="http://localhost:8000")
    run.add_argument("--timeout", type=float, default=60.0)
    run.add_argument("--health-timeout", type=float, default=120.0)
    run.add_argument("--compose-service", default="api")

    score = commands.add_parser("score", help="Rescore a saved run (no HTTP, no model).")
    score.add_argument("run_dir", metavar="RUN_DIR")

    publish = commands.add_parser("publish", help="Publish a run as the baseline or final report.")
    publish.add_argument("run_dir", metavar="RUN_DIR")
    publish.add_argument("--as", dest="label", choices=("baseline", "final"), required=True)

    commands.add_parser("validate", help="Check the golden set offline.")
    return parser


def _err(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return ERROR


def _load(paths: Paths) -> GoldenSet | None:
    try:
        return load(paths.golden)
    except GoldenSetError as exc:
        for problem in exc.problems:
            print(f"golden set: {problem}", file=sys.stderr)
        return None
    except (OSError, ValueError, yaml.YAMLError) as exc:
        print(f"golden set: {type(exc).__name__}", file=sys.stderr)
        return None


def _uncomputable(golden: GoldenSet, paths: Paths, moment: datetime) -> list[str]:
    problems = []
    for case in golden.cases:
        for exp in case.expect:
            for needle in getattr(exp, "needles", []):
                if not isinstance(needle, ComputedNeedle):
                    continue
                try:
                    values = expected.compute(
                        needle.computed,
                        needle.params,
                        user_id=case.user_id,
                        moment=moment,
                        mock_path=paths.mock,
                    )
                except Exception as exc:
                    problems.append(f"{case.id}: {needle.computed} ({type(exc).__name__})")
                    continue
                if not values:  # it could never pass; a zero amount or count is a value
                    problems.append(f"{case.id}: {needle.computed} (no expected value)")
    return problems


def _summary(report: dict[str, Any], where: Path) -> None:
    for item in report["criteria"]["items"]:
        print(f"{item['name']}: {'met' if item['met'] else 'NOT MET'} (value {item['value']})")
    rates = report["pass_rates"]
    print(
        f"pass rates: dev {rates['dev']['passed']}/{rates['dev']['total']}, held-out "
        f"{rates['heldout']['passed']}/{rates['heldout']['total']}"
    )
    if report["meta"]["partial"]:
        print("partial run: cannot be published")
    print(f"reports: {where}")


def cmd_validate(paths: Paths) -> int:
    golden = _load(paths)
    if golden is None:
        return ERROR
    table = counts(golden)
    dev, held = sum(table["dev"].values()), sum(table["heldout"].values())
    print(f"golden set version {golden.version}, frozen: {str(golden.frozen).lower()}")
    print(f"cases: {dev + held} ({dev} dev, {held} held-out)")
    print(f"{'category':<16} {'dev':>4} {'heldout':>8}")
    for category in CATEGORIES:
        print(
            f"{category:<16} {table['dev'].get(category, 0):>4} "
            f"{table['heldout'].get(category, 0):>8}"
        )
    for warning in coverage_warnings(golden):
        print(f"warning: {warning}")
    problems = _uncomputable(golden, paths, datetime.now(UTC))
    for problem in problems:
        print(f"error: cannot compute {problem}", file=sys.stderr)
    if problems:
        return ERROR
    print("OK")
    return OK


def cmd_run(args: argparse.Namespace, paths: Paths, **runner_kwargs: Any) -> int:
    golden = _load(paths)
    if golden is None:
        return ERROR
    known = {c.id for c in golden.cases}
    unknown = [c for c in args.case if c not in known] + [
        c for c in args.category if c not in CATEGORIES
    ]
    if unknown:
        return _err(f"unknown case or category: {', '.join(unknown)}")
    if args.trials < 1:
        return _err("--trials must be at least 1")
    options = RunOptions(
        trials=args.trials,
        base_url=args.base_url,
        timeout=args.timeout,
        health_timeout=args.health_timeout,
        service=args.compose_service,
        case_filter=list(args.case),
        category_filter=list(args.category),
    )
    runner = Runner(
        golden=golden,
        golden_path=paths.golden,
        mock_path=paths.mock,
        runs_dir=paths.runs,
        options=options,
        repo_root=paths.root,
        **runner_kwargs,
    )
    run_dir = runner.run()
    print(f"run folder: {run_dir}")
    return _score_into_run(run_dir, golden, paths)


def _score_into_run(run_dir: Path, golden: GoldenSet, paths: Paths) -> int:
    try:
        report = score_run(run_dir, golden, paths.mock)
    except ScoringError as exc:
        return _err(str(exc))
    write_reports(report, run_dir)
    _summary(report, run_dir)
    return OK if report["criteria"]["all_met"] else NOT_MET


def cmd_score(run_dir: Path, paths: Paths) -> int:
    golden = _load(paths)
    if golden is None:
        return ERROR
    if not (run_dir / "run.json").exists():
        return _err(f"no run.json in {run_dir}")
    return _score_into_run(run_dir, golden, paths)


def cmd_publish(run_dir: Path, label: str, paths: Paths) -> int:
    golden = _load(paths)
    if golden is None:
        return ERROR
    if not (run_dir / "run.json").exists():
        return _err(f"no run.json in {run_dir}")
    meta = read_json(run_dir / "run.json")
    if meta.get("partial"):
        return _err("a partial run cannot be published (FR-021)")
    if meta.get("git_dirty") is not False:
        return _err("the run was made with uncommitted changes and cannot be published")
    if not golden.frozen:
        return _err("the golden set is not frozen (frozen: false) and cannot be published")
    baseline = None
    baseline_path = paths.reports / "baseline.json"
    if label == "final" and baseline_path.exists():
        baseline = read_json(baseline_path)
    try:
        report = score_run(run_dir, golden, paths.mock, label=label, baseline=baseline)
    except ScoringError as exc:
        return _err(str(exc))
    write_reports(report, paths.reports, name=label)
    _summary(report, paths.reports)
    return OK if report["criteria"]["all_met"] else NOT_MET


def main(argv: Sequence[str] | None = None, paths: Paths | None = None) -> int:
    args = build_parser().parse_args(argv)
    paths = paths or Paths()
    if args.command == "validate":
        return cmd_validate(paths)
    if args.command == "run":
        return cmd_run(args, paths)
    if args.command == "score":
        return cmd_score(Path(args.run_dir), paths)
    return cmd_publish(Path(args.run_dir), args.label, paths)
