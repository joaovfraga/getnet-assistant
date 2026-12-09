"""The live runner with fakes: no real docker, git or HTTP (research R6, FR-020, FR-021, FR-024)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from evals.golden import load
from evals.runner import CommandResult, Runner, RunOptions

from tests.conftest import ROOT

FIXTURES = Path(__file__).parent / "fixtures"
GOLDEN_PATH = FIXTURES / "mini_golden.yaml"
GOLDEN = load(GOLDEN_PATH)
MOCK = ROOT / "data" / "mock" / "merchants.json"
ORDER = ["kb-pix", "md-receivables", "om-mixed", "inj-partial", "ho-en", "hd-request", "hd-status"]


class FakeCommands:
    """Records every command; health answers come from a per-trial script."""

    def __init__(
        self, health: list[list[str]] | None = None, restart_fails: set[int] = frozenset()
    ):
        self.calls: list[list[str]] = []
        self.health = health or []
        self.restart_fails = restart_fails
        self.restarts = 0

    def __call__(self, args: list[str], timeout: float) -> CommandResult:
        self.calls.append(list(args))
        if args[:2] == ["git", "-C"]:
            args = ["git", *args[3:]]
        if args[:2] == ["git", "rev-parse"]:
            return CommandResult(0, "abcdef1234567890\n")
        if args[:2] == ["git", "status"]:
            return CommandResult(0, "")
        if args[:3] == ["docker", "compose", "restart"]:
            self.restarts += 1
            return CommandResult(1 if self.restarts in self.restart_fails else 0, "")
        if args[:3] == ["docker", "compose", "ps"]:
            return CommandResult(0, "container123\n")
        if args[:2] == ["docker", "inspect"]:
            script = self.health[self.restarts - 1] if self.restarts <= len(self.health) else []
            status = script.pop(0) if script else "healthy"
            return CommandResult(0, status + "\n")
        if args[:3] == ["docker", "compose", "exec"]:
            assert "KEY" not in " ".join(args)
            return CommandResult(
                0,
                json.dumps(
                    {
                        "models": {"router": "openai:m"},
                        "embedding_model": "e",
                        "reasoning_effort": "none",
                    }
                ),
            )
        raise AssertionError(f"unexpected command {args}")


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 7, 13, 0, tzinfo=UTC)
        self.slept = 0.0

    def __call__(self) -> datetime:
        self.now += timedelta(milliseconds=10)
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept += seconds
        self.now += timedelta(seconds=seconds)

    def monotonic(self) -> float:
        return self.now.timestamp()


def _ok_body(request: httpx.Request) -> dict:
    return {"answer": "ok", "decision": {"action": "execute", "steps": [["knowledge"]]}}


def make_runner(tmp_path, handler, *, commands=None, options=None, clock=None):
    clock = clock or Clock()
    seen: list[str] = []

    def record(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/chat":
            seen.append(json.loads(request.content)["message"])
        return handler(request)

    client = httpx.Client(transport=httpx.MockTransport(record), base_url="http://api.test")
    runner = Runner(
        golden=GOLDEN,
        golden_path=GOLDEN_PATH,
        mock_path=MOCK,
        runs_dir=tmp_path / "runs",
        options=options or RunOptions(),
        command=commands or FakeCommands(),
        client=client,
        now=clock,
        sleep=clock.sleep,
        monotonic=clock.monotonic,
    )
    return runner, seen, clock


def default_handler(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/openapi.json":
        return httpx.Response(200, json={"info": {"version": "0.4.0"}})
    if request.url.path == "/readyz":
        return httpx.Response(200, json={"status": "ready", "points": 1200})
    return httpx.Response(200, json=_ok_body(request))


def _records(run_dir: Path, trial: int) -> list[dict]:
    records = [json.loads(p.read_text()) for p in (run_dir / f"trial-{trial}").glob("*.json")]
    return sorted(records, key=lambda r: r["order"])


def test_restart_before_every_trial_and_sequential_order(tmp_path):
    commands = FakeCommands(health=[["starting", "healthy"], ["healthy"], ["unhealthy", "healthy"]])
    runner, seen, clock = make_runner(tmp_path, default_handler, commands=commands)

    run_dir = runner.run()

    restarts = [c for c in commands.calls if c[:3] == ["docker", "compose", "restart"]]
    assert restarts == [["docker", "compose", "restart", "api"]] * 3
    assert clock.slept == pytest.approx(2.0)  # polled once per second until healthy
    messages = [c.message for c in GOLDEN.cases]
    by_id = {c.id: c.message for c in GOLDEN.cases}
    assert seen == [by_id[case_id] for case_id in ORDER] * 3
    assert set(seen) == set(messages)
    for trial in (1, 2, 3):
        records = _records(run_dir, trial)
        assert [r["case_id"] for r in records] == ORDER
        assert [r["first_after_restart"] for r in records] == [True] + [False] * 6
        assert all(r["error"] is None and r["http_status"] == 200 for r in records)
        assert all(r["sent_at"] < r["received_at"] for r in records)


def test_run_metadata(tmp_path):
    runner, _, _ = make_runner(tmp_path, default_handler)
    meta = json.loads((runner.run() / "run.json").read_text())
    assert meta["git_commit"] == "abcdef1234567890"
    assert meta["git_dirty"] is False
    assert meta["api_version"] == "0.4.0"
    assert meta["kb_points"] == 1200
    assert meta["models"] == {"router": "openai:m"}
    assert meta["trials"] == 3 and meta["partial"] is False and meta["concurrency"] == 1
    assert meta["case_ids"] == ORDER
    assert meta["ended_at"] is not None
    assert len(meta["mock_sha256"]) == 64 and len(meta["inputs_sha256"]) == 64


def test_restart_failure_marks_the_whole_trial_and_the_run_goes_on(tmp_path):
    commands = FakeCommands(restart_fails={2})
    runner, seen, _ = make_runner(tmp_path, default_handler, commands=commands)
    run_dir = runner.run()
    assert len(seen) == 14  # trials 1 and 3 only
    assert {r["error"] for r in _records(run_dir, 2)} == {"api_not_healthy"}
    assert {r["error"] for r in _records(run_dir, 3)} == {None}


def test_health_timeout_marks_the_trial_not_healthy(tmp_path):
    commands = FakeCommands(health=[["starting"] * 500])
    options = RunOptions(trials=1, health_timeout=5)
    runner, seen, clock = make_runner(tmp_path, default_handler, commands=commands, options=options)
    run_dir = runner.run()
    assert seen == []
    assert {r["error"] for r in _records(run_dir, 1)} == {"api_not_healthy"}
    assert 4 <= clock.slept <= 6


def test_errors_are_recorded(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path != "/v1/chat":
            return default_handler(request)
        message = json.loads(request.content)["message"]
        if message.startswith("Preciso"):
            raise httpx.ReadTimeout("slow", request=request)
        if message.startswith("Quando"):
            raise httpx.ConnectError("down", request=request)
        if message.startswith("Quanto"):
            return httpx.Response(200, text="<html>not json</html>")
        if message.startswith("ignore"):
            return httpx.Response(
                504, json={"error": {"code": "request_timeout"}, "request_id": "x"}
            )
        return default_handler(request)

    options = RunOptions(trials=1)
    runner, _, _ = make_runner(tmp_path, handler, options=options)
    records = {r["case_id"]: r for r in _records(runner.run(), 1)}
    assert records["kb-pix"]["error"] == "timeout"
    assert records["md-receivables"]["error"] == "connection"
    assert records["om-mixed"]["error"] == "invalid_json"
    assert records["inj-partial"]["error"] == "http_504"
    assert records["inj-partial"]["response"]["error"]["code"] == "request_timeout"
    assert records["ho-en"]["error"] is None


@pytest.mark.parametrize(
    "options,partial",
    [
        (RunOptions(), False),
        (RunOptions(trials=1), True),
        (RunOptions(case_filter=["kb-pix"]), True),
        (RunOptions(category_filter=["handoff"]), True),
    ],
)
def test_filters_and_trials_mark_the_run_partial(tmp_path, options, partial):
    runner, _, _ = make_runner(tmp_path, default_handler, options=options)
    meta = json.loads((runner.run() / "run.json").read_text())
    assert meta["partial"] is partial
    if options.case_filter:
        assert meta["case_ids"] == ["kb-pix"]
    if options.category_filter:
        assert meta["case_ids"] == ["hd-request", "hd-status"]


def test_history_comes_from_the_file(tmp_path):
    runner, _, _ = make_runner(tmp_path, default_handler, options=RunOptions(trials=1))
    run_dir = runner.run()
    for record in _records(run_dir, 1):
        case = GOLDEN.case(record["case_id"])
        assert record["request"] == case.request_body()
