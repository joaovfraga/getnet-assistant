"""Studio scenarios against the golden set (spec 005 FR-031 to FR-033, research D6)."""

import json
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCENARIOS = json.loads((ROOT / "studio/src/data/scenarios.json").read_text(encoding="utf-8"))
GOLDEN = {
    case["id"]: case
    for case in yaml.safe_load((ROOT / "evals/golden_set.yaml").read_text(encoding="utf-8"))[
        "cases"
    ]
}
MERCHANT_IDS = {
    m["profile"]["merchant_id"]
    for m in json.loads((ROOT / "data/mock/merchants.json").read_text(encoding="utf-8"))[
        "merchants"
    ]
}

ALLOWED_TAGS = {
    "knowledge",
    "web_search",
    "merchant_data",
    "multi_agent",
    "handoff",
    "history",
    "security",
    "isolation",
    "language",
    "unknown_account",
}
RECOMMENDED = {
    "Multi-agent orchestration",
    "Security & customer isolation",
    "Multi-turn troubleshooting",
}
CHALLENGES = [s for s in SCENARIOS if s["challenge"]]


def test_eighteen_scenarios_with_unique_ids():
    assert len(SCENARIOS) == 18
    assert len({s["id"] for s in SCENARIOS}) == 18


def test_three_recommended_by_title():
    assert {s["title"] for s in SCENARIOS if s["recommended"]} == RECOMMENDED
    assert sum(s["recommended"] for s in SCENARIOS) == 3


def test_ten_challenges_cover_s01_to_s10():
    ids = sorted(s["golden_case_id"] for s in CHALLENGES)
    assert len(ids) == 10
    assert [i.split("-")[0] for i in ids] == [f"s{n:02d}" for n in range(1, 11)]
    assert all("golden_case_id" not in s for s in SCENARIOS if not s["challenge"])


@pytest.mark.parametrize("scenario", CHALLENGES, ids=lambda s: s["golden_case_id"])
def test_challenge_message_equals_golden_case(scenario):
    case = GOLDEN[scenario["golden_case_id"]]
    assert scenario["messages"][0] == case["message"]


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s["id"])
def test_shape_and_capability_tags(scenario):
    assert scenario["title"] and scenario["expected"]
    assert scenario["messages"] and all(m.strip() for m in scenario["messages"])
    assert scenario["capabilities"]
    assert set(scenario["capabilities"]) <= ALLOWED_TAGS
    # A simulated merchant, or the account that does not exist
    assert scenario["customer"] in MERCHANT_IDS | {"cliente2024"}


def test_every_capability_has_a_scenario():
    assert {tag for s in SCENARIOS for tag in s["capabilities"]} == ALLOWED_TAGS
