"""The served API and the router schema match the current design contracts.

Spec 005 (research R3, FR-043) moved the OpenAPI contract to `specs/005-agent-studio/contracts`
(API 0.5.0). Documented changes to this module, each additive, none weakened:

- `design` reads the 005 `openapi.yaml`; the router decision schema is still read from 004,
  where it lives unchanged (005 does not touch the router).
- `test_version_has_one_source` expects 0.5.0 instead of 0.4.0: the version is the only changed
  value of an existing field.
- `test_required_fields_match` also covers the four new schemas (`RetrievalDetail`,
  `KnowledgeHit`, `WebResult`, `RetrievalFinding`).
- New `test_new_fields_are_optional`: `ChatRequest.include_retrieval`, `ToolCallRecord.retrieval`
  and `ChatResponse.retrieval_findings` exist in both contracts and are in no `required` set
  (`ToolCallRecord` uses `json_schema_serialization_defaults_required`, so this is checked on the
  served schema too).
- New `test_existing_schemas_unchanged_since_004`: every `required` set and every enum of the 004
  schemas is identical in the 005 contract (enums compared on the 004 property paths).
"""

import json

import pytest
import yaml

from getnet_assistant import __version__
from getnet_assistant.graph.state import RouterDecision
from tests.conftest import ROOT

CONTRACTS = ROOT / "specs" / "005-agent-studio" / "contracts"
CONTRACTS_004 = ROOT / "specs" / "004-evaluation-observability" / "contracts"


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
        "RetrievalDetail",
        "KnowledgeHit",
        "WebResult",
        "RetrievalFinding",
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
    design = json.loads((CONTRACTS_004 / "router-decision.schema.json").read_text(encoding="utf-8"))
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
    """SC-010, research R14: served version = `__version__` = contract version (spec 005: 0.5.0,
    was 0.4.0)."""
    assert served["info"]["version"] == __version__ == design["info"]["version"] == "0.5.0"


NEW_OPTIONAL_FIELDS = [
    ("ChatRequest", "include_retrieval"),
    ("ToolCallRecord", "retrieval"),
    ("ChatResponse", "retrieval_findings"),
]


@pytest.mark.parametrize(("name", "field"), NEW_OPTIONAL_FIELDS)
def test_new_fields_are_optional(design, served, name, field):
    """Spec 005 (D1, R3): the three new properties exist and are never required."""
    for spec in (design, served):
        schema = _components(spec)[name]
        assert field in schema["properties"]
        assert field not in schema.get("required", [])


@pytest.fixture(scope="module")
def design_004():
    return yaml.safe_load((CONTRACTS_004 / "openapi.yaml").read_text(encoding="utf-8"))


def test_existing_schemas_unchanged_since_004(design, design_004):
    """Spec 005 (FR-043): only the version and additive schema changed."""
    old, new = _components(design_004), _components(design)
    assert set(old) <= set(new)
    for name in old:
        assert set(new[name].get("required", [])) == set(old[name].get("required", [])), name
        old_enums = _enums(design_004, old[name])
        new_enums = _enums(design, new[name])
        assert {path: new_enums.get(path) for path in old_enums} == old_enums, name
    assert set(design["paths"]) == set(design_004["paths"])
