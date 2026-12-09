"""Live runs (research R6): restart the API before each trial, wait for Docker's health check,
then send the cases one at a time and save every raw record.

`docker` and `git` go through a `CommandRunner` seam, and HTTP through an injectable
`httpx.Client`, so the offline tests use fakes. The evaluator never reads or prints keys: the
model names come from `Settings().model_for(node)` printed inside the running container.
"""

from __future__ import annotations

import json
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

import httpx

from evals.golden import Case, GoldenSet, execution_order, file_sha256, inputs_sha256

NODES = ("router", "knowledge", "customer_support", "escalation", "personality")
MODELS_SCRIPT = (
    "import json;from getnet_assistant.config import Settings;s=Settings();"
    "print(json.dumps({'models':{n:s.model_for(n) for n in "
    + repr(NODES)
    + "},'embedding_model':s.EMBEDDING_MODEL,'reasoning_effort':s.MODEL_REASONING_EFFORT}))"
)
API_NOT_HEALTHY = "api_not_healthy"


@dataclass(frozen=True)
class CommandResult:
    returncode: int
    stdout: str


class CommandRunner(Protocol):
    def __call__(self, args: list[str], timeout: float) -> CommandResult: ...


def subprocess_runner(args: list[str], timeout: float) -> CommandResult:
    try:
        done = subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return CommandResult(returncode=1, stdout="")
    return CommandResult(returncode=done.returncode, stdout=done.stdout)


def iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parse_iso(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


@dataclass
class RunOptions:
    trials: int = 3
    base_url: str = "http://localhost:8000"
    timeout: float = 60.0
    health_timeout: float = 120.0
    service: str = "api"
    case_filter: list[str] = field(default_factory=list)
    category_filter: list[str] = field(default_factory=list)

    @property
    def partial(self) -> bool:
        return bool(self.case_filter or self.category_filter) or self.trials != 3


def select(golden: GoldenSet, options: RunOptions) -> list[Case]:
    cases = golden.cases
    if options.case_filter:
        cases = [c for c in cases if c.id in options.case_filter]
    if options.category_filter:
        cases = [c for c in cases if c.category in options.category_filter]
    return execution_order(cases)


class Runner:
    def __init__(
        self,
        *,
        golden: GoldenSet,
        golden_path: Path,
        mock_path: Path,
        runs_dir: Path,
        options: RunOptions,
        command: CommandRunner = subprocess_runner,
        client: httpx.Client | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        repo_root: Path | None = None,
    ) -> None:
        self.golden = golden
        self.golden_path = golden_path
        self.mock_path = mock_path
        self.runs_dir = runs_dir
        self.options = options
        self.command = command
        self.client = client or httpx.Client(base_url=options.base_url, timeout=options.timeout)
        self.now = now
        self.sleep = sleep
        self.monotonic = monotonic
        self.repo_root = repo_root

    # --- metadata (FR-028) -------------------------------------------------------------------

    def _git(self, *args: str) -> CommandResult:
        prefix = ["git", "-C", str(self.repo_root)] if self.repo_root else ["git"]
        return self.command([*prefix, *args], 30)

    def _get_json(self, path: str) -> dict[str, Any] | None:
        try:
            response = self.client.get(path)
            return response.json() if response.status_code == 200 else None
        except Exception:
            return None

    def metadata(self, cases: list[Case], started: datetime) -> dict[str, Any]:
        head = self._git("rev-parse", "HEAD")
        status = self._git("status", "--porcelain")
        openapi = self._get_json("/openapi.json") or {}
        ready = self._get_json("/readyz") or {}
        exec_result = self.command(
            [
                "docker",
                "compose",
                "exec",
                "-T",
                self.options.service,
                "python",
                "-c",
                MODELS_SCRIPT,
            ],
            60,
        )
        config: dict[str, Any] = {}
        if exec_result.returncode == 0:
            try:
                config = json.loads(exec_result.stdout.strip().splitlines()[-1])
            except (ValueError, IndexError):
                config = {}
        return {
            "git_commit": head.stdout.strip() if head.returncode == 0 else None,
            "git_dirty": bool(status.stdout.strip()) if status.returncode == 0 else True,
            "api_version": (openapi.get("info") or {}).get("version"),
            "models": config.get("models"),
            "embedding_model": config.get("embedding_model"),
            "reasoning_effort": config.get("reasoning_effort"),
            "kb_points": ready.get("points"),
            "golden_set_version": self.golden.version,
            "golden_set_sha256": file_sha256(self.golden_path),
            "inputs_sha256": inputs_sha256(self.golden),
            "mock_sha256": file_sha256(self.mock_path),
            "started_at": iso(started),
            "ended_at": None,
            "trials": self.options.trials,
            "partial": self.options.partial,
            "filters": {
                "case": list(self.options.case_filter),
                "category": list(self.options.category_filter),
            },
            "options": {
                "base_url": self.options.base_url,
                "timeout": self.options.timeout,
                "health_timeout": self.options.health_timeout,
                "service": self.options.service,
            },
            "case_ids": [c.id for c in cases],
            "percentile_method": "nearest-rank",
            "concurrency": 1,
        }

    # --- trials ------------------------------------------------------------------------------

    def restart_and_wait(self) -> bool:
        service = self.options.service
        if self.command(["docker", "compose", "restart", service], 120).returncode != 0:
            return False
        deadline = self.monotonic() + self.options.health_timeout
        while True:
            ps = self.command(["docker", "compose", "ps", "-q", service], 30)
            container = ps.stdout.strip().splitlines()[0] if ps.stdout.strip() else ""
            if container:
                inspect = self.command(
                    ["docker", "inspect", "--format", "{{.State.Health.Status}}", container], 30
                )
                if inspect.returncode == 0 and inspect.stdout.strip() == "healthy":
                    return True
            if self.monotonic() >= deadline:
                return False
            self.sleep(1.0)

    def send(self, case: Case, trial: int, order: int, first: bool) -> dict[str, Any]:
        body = case.request_body()
        sent = self.now()
        started = time.perf_counter()
        record: dict[str, Any] = {
            "case_id": case.id,
            "trial": trial,
            "order": order,
            "first_after_restart": first,
            "request": body,
            "sent_at": iso(sent),
            "received_at": None,
            "client_latency_ms": None,
            "http_status": None,
            "response": None,
            "error": None,
        }
        try:
            response = self.client.post("/v1/chat", json=body)
            record["http_status"] = response.status_code
            try:
                record["response"] = response.json()
            except ValueError:
                record["error"] = "invalid_json"
            if record["error"] is None and response.status_code != 200:
                record["error"] = f"http_{response.status_code}"
        except httpx.TimeoutException:
            record["error"] = "timeout"
        except httpx.TransportError:
            record["error"] = "connection"
        except Exception:
            record["error"] = "evaluator_error"
        record["received_at"] = iso(self.now())
        record["client_latency_ms"] = int((time.perf_counter() - started) * 1000)
        return record

    def not_healthy(self, case: Case, trial: int, order: int) -> dict[str, Any]:
        moment = iso(self.now())
        return {
            "case_id": case.id,
            "trial": trial,
            "order": order,
            "first_after_restart": order == 1,
            "request": case.request_body(),
            "sent_at": moment,
            "received_at": moment,
            "client_latency_ms": None,
            "http_status": None,
            "response": None,
            "error": API_NOT_HEALTHY,
        }

    def run(self) -> Path:
        cases = select(self.golden, self.options)
        started = self.now()
        meta = self.metadata(cases, started)
        sha7 = (meta["git_commit"] or "nogit")[:7]
        run_dir = self.runs_dir / f"{started.astimezone(UTC):%Y%m%dT%H%M%SZ}-{sha7}"
        run_dir.mkdir(parents=True, exist_ok=False)
        write_json(run_dir / "run.json", meta)
        for trial in range(1, self.options.trials + 1):
            folder = run_dir / f"trial-{trial}"
            folder.mkdir()
            healthy = self.restart_and_wait()
            for order, case in enumerate(cases, start=1):
                if healthy:
                    record = self.send(case, trial, order, first=order == 1)
                else:
                    record = self.not_healthy(case, trial, order)
                write_json(folder / f"{case.id}.json", record)
        meta["ended_at"] = iso(self.now())
        write_json(run_dir / "run.json", meta)
        return run_dir


def write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))
