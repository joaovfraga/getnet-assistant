"""The served API and the router schema match the current design contracts (specs/004)."""

import json

import pytest
import yaml

from getnet_assistant import __version__
from getnet_assistant.graph.state import RouterDecision
from tests.conftest import ROOT

CONTRACTS = ROOT / "specs" / "004-evaluation-observability" / "contracts"


@pytest.fixture(scope="module")
def design():
    return yaml.safe_load((CONTRACTS / "openapi.yaml").read_text(encoding="utf-8"))


@pytest.fixture
def served(harness):
    return harness.app().openapi()


def _resolve(spec, schema):
    while "$ref" in schema:
        name = schema["$ref"].rsplit("/", 1)[-1]
        schema = _components(spec)[name]
    return schema


def _components(spec):
    schemas = spec.get("components", {}).get("schemas", {}) or spec.get("$defs", {})
    # FastAPI may suffix output-only variants with "-Output".
    for name in list(schemas):
        if name.endswith("-Output"):
            schemas.setdefault(name.removesuffix("-Output"), schemas[name])
    return schemas


def _enums(spec, schema, path="", seen=None):
    """Map of property path -> enum values, following refs, anyOf and arrays."""
    seen = seen or set()
    found: dict[str, set] = {}
    if "$ref" in schema:
        ref = schema["$ref"]
        if ref in seen:
            return found
        return _enums(spec, _resolve(spec, schema), path, seen | {ref})
    if "enum" in schema:
        found[path] = set(schema["enum"])
    if "const" in schema:
        found[path] = {schema["const"]}
    for key in ("anyOf", "oneOf", "allOf"):
        for option in schema.get(key, []):
            for p, values in _enums(spec, option, path, seen).items():
                found.setdefault(p, set()).update(values)
    if "items" in schema:
        found.update(_enums(spec, schema["items"], f"{path}[]", seen))
    for name, prop in schema.get("properties", {}).items():
        found.update(_enums(spec, prop, f"{path}.{name}", seen))
    return found


def _required(spec, name):
    return set(_components(spec)[name].get("required", []))


@pytest.mark.parametrize(
    "name",
    [
        "ChatRequest",
        "ChatResponse",
        "DecisionView",
        "AgentTask",
        "AgentReport",
        "ToolCallRecord",
        "Source",
        "TokenUsage",
        "ErrorResponse",
        "GuardrailFinding",
        "HistoryItem",
        "HandoffView",
    ],
)
def test_required_fields_match(design, served, name):
    assert _required(served, name) == _required(design, name)


@pytest.mark.parametrize(
    "name", ["ChatRequest", "ChatResponse", "ErrorResponse", "GuardrailFinding"]
)
def test_enums_match(design, served, name):
    design_schema = _components(design)[name]
    served_schema = _components(served)[name]
    assert _enums(served, served_schema) == _enums(design, design_schema)


def test_chat_request_constraints(served):
    schema = _components(served)["ChatRequest"]
    message, user_id = schema["properties"]["message"], schema["properties"]["user_id"]
    assert (message["minLength"], message["maxLength"]) == (1, 2000)
    assert (user_id["minLength"], user_id["maxLength"]) == (1, 64)
    assert user_id["pattern"] == "^[A-Za-z0-9_.-]+$"
    assert schema.get("additionalProperties") is False


def test_paths_and_status_codes(design, served):
    assert set(design["paths"]) <= set(served["paths"])
    chat = served["paths"]["/v1/chat"]["post"]["responses"]
    assert {"200", "422", "500", "504"} <= set(chat)


def test_router_decision_schema_matches_contract():
    design = json.loads((CONTRACTS / "router-decision.schema.json").read_text(encoding="utf-8"))
    served = RouterDecision.model_json_schema()
    assert set(served["properties"]) == set(design["properties"])
    assert set(served["required"]) == set(design["required"])
    assert served.get("additionalProperties") is False
    assert _enums(served, served) == _enums(design, design)
    for name in ("RoutePlan", "AgentTask"):
        served_def = served["$defs"][name]
        design_def = design["$defs"][name]
        assert set(served_def["properties"]) == set(design_def["properties"])
        assert set(served_def["required"]) == set(design_def["required"])
        assert served_def.get("additionalProperties") is False


def test_version_has_one_source(design, served):
    """SC-010, research R14: served version = `__version__` = contract version (0.4.0)."""
    assert served["info"]["version"] == __version__ == design["info"]["version"] == "0.4.0"
