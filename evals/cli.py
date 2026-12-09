"""Evaluator CLI (contracts/eval-cli.md): run, score, publish and validate. Exit 0/1/2."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence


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


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    print(f"{args.command}: not implemented yet", file=sys.stderr)
    return 2
