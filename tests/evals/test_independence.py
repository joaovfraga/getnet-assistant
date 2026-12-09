"""The evaluator is independent of the application (FR-014, FR-017, research R5)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from evals.fixed_texts import FIXED_TEXTS

from getnet_assistant.guardrails.notices import NOTICES
from tests.conftest import ROOT

SRC = ROOT / "src"
EVALS = ROOT / "evals"
FORBIDDEN = (
    "getnet_assistant.guardrails",
    "getnet_assistant.tools",
    "getnet_assistant.prompts",
    "getnet_assistant.graph",
)
# Until US3 adds it to notices.py (T056); T062 removes this exception.
NOT_YET_IN_NOTICES = {"partial_injection"}


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


def test_no_module_under_src_imports_evals():
    for path in SRC.rglob("*.py"):
        for name in _imports(path):
            assert name != "evals" and not name.startswith("evals."), path


def test_evals_imports_no_guardrail_tool_prompt_or_graph_module():
    for path in EVALS.rglob("*.py"):
        for name in _imports(path):
            for forbidden in FORBIDDEN:
                assert name != forbidden and not name.startswith(f"{forbidden}."), (path, name)


@pytest.mark.parametrize("kind", sorted(FIXED_TEXTS))
def test_fixed_texts_equal_the_application_notices(kind):
    if kind not in NOTICES:
        assert kind in NOT_YET_IN_NOTICES, f"{kind} is missing from notices.py"
        return
    for language in ("pt", "en", "es"):
        assert FIXED_TEXTS[kind][language] == NOTICES[kind][language], (kind, language)


def test_every_application_notice_has_an_evaluator_copy():
    assert set(NOTICES) <= set(FIXED_TEXTS)
