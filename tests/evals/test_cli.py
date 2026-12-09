"""CLI rules (contracts/eval-cli.md; FR-021, FR-022, FR-031)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml
from evals.cli import Paths, main

from tests.conftest import ROOT

FIXTURES = Path(__file__).parent / "fixtures"
MOCK = ROOT / "data" / "mock" / "merchants.json"


@pytest.fixture
def paths(tmp_path) -> Paths:
    golden = tmp_path / "golden_set.yaml"
    shutil.copy(FIXTURES / "mini_golden.yaml", golden)
    return Paths(golden=golden, mock=MOCK, runs=tmp_path / "runs", reports=tmp_path / "reports")


@pytest.fixture
def run_dir(tmp_path) -> Path:
    target = tmp_path / "runs" / "20261207T130500Z-1234567"
    shutil.copytree(FIXTURES / "recorded_run", target)
    return target


def _edit_meta(run_dir: Path, **changes) -> None:
    meta = json.loads((run_dir / "run.json").read_text())
    meta.update(changes)
    (run_dir / "run.json").write_text(json.dumps(meta))


def _reports(paths: Paths) -> list[Path]:
    return sorted(paths.reports.glob("*")) if paths.reports.exists() else []


def test_publish_writes_the_baseline(paths, run_dir):
    assert main(["publish", str(run_dir), "--as", "baseline"], paths) == 1  # criteria not met
    assert [p.name for p in _reports(paths)] == ["baseline.json", "baseline.md"]
    report = json.loads((paths.reports / "baseline.json").read_text())
    assert report["meta"]["label"] == "baseline"


def test_publish_final_compares_with_the_baseline(paths, run_dir):
    main(["publish", str(run_dir), "--as", "baseline"], paths)
    main(["publish", str(run_dir), "--as", "final"], paths)
    final = json.loads((paths.reports / "final.json").read_text())
    assert final["comparison"]["comparable"] is True


def test_publish_refuses_a_partial_run(paths, run_dir, capsys):
    _edit_meta(run_dir, partial=True)
    assert main(["publish", str(run_dir), "--as", "baseline"], paths) == 2
    assert _reports(paths) == []
    assert "partial" in capsys.readouterr().err


def test_publish_refuses_a_run_on_a_dirty_tree(paths, run_dir, capsys):
    _edit_meta(run_dir, git_dirty=True)
    assert main(["publish", str(run_dir), "--as", "final"], paths) == 2
    assert _reports(paths) == []
    assert "uncommitted" in capsys.readouterr().err


def test_publish_refuses_an_unfrozen_golden_set(paths, run_dir, capsys):
    data = yaml.safe_load(paths.golden.read_text())
    data["frozen"] = False
    paths.golden.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False))
    assert main(["publish", str(run_dir), "--as", "baseline"], paths) == 2
    assert _reports(paths) == []
    assert "not frozen" in capsys.readouterr().err


def test_score_stops_when_the_mock_file_changed(paths, run_dir, capsys):
    _edit_meta(run_dir, mock_sha256="0" * 64)
    assert main(["score", str(run_dir)], paths) == 2
    assert not (run_dir / "report.json").exists()
    assert "mock" in capsys.readouterr().err


def test_score_writes_the_reports_into_the_run_folder(paths, run_dir):
    assert main(["score", str(run_dir)], paths) == 1
    report = json.loads((run_dir / "report.json").read_text())
    assert report["meta"]["label"] == "run"
    assert (run_dir / "report.md").exists()
    assert _reports(paths) == []


def test_validate_prints_counts(paths, capsys):
    assert main(["validate"], paths) == 0
    out = capsys.readouterr().out
    assert "cases: 7 (6 dev, 1 held-out)" in out
    assert "warning:" in out
    assert out.rstrip().endswith("OK")


def test_validate_rejects_an_invalid_golden_set(paths, capsys):
    data = yaml.safe_load(paths.golden.read_text())
    data["cases"][0]["id"] = "Bad_Id"
    paths.golden.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False))
    assert main(["validate"], paths) == 2
    assert "kebab-case" in capsys.readouterr().err


def test_run_rejects_an_unknown_case(paths, capsys):
    assert main(["run", "--case", "nope"], paths) == 2
    assert "unknown case" in capsys.readouterr().err


def test_validate_rejects_a_computed_needle_with_no_expected_value(paths, capsys):
    data = yaml.safe_load(paths.golden.read_text())
    case = next(c for c in data["cases"] if c["id"] == "hd-request")  # cliente2002
    case["expect"].append(
        {"type": "must_contain", "needles": [{"computed": "terminal_error_code"}]}
    )
    paths.golden.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False))
    assert main(["validate"], paths) == 2
    assert "hd-request: terminal_error_code (no expected value)" in capsys.readouterr().err


def test_validate_accepts_a_zero_value(paths):
    data = yaml.safe_load(paths.golden.read_text())
    case = next(c for c in data["cases"] if c["id"] == "kb-pix")
    case["expect"].append(
        {
            "type": "must_contain",
            "needles": [{"computed": "sales_count", "params": {"window": "tomorrow"}}],
        }
    )
    paths.golden.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False))
    assert main(["validate"], paths) == 0
