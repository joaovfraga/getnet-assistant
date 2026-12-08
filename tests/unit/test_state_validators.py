import pytest
from pydantic import ValidationError

from getnet_assistant.graph.state import (
    MerchantContext,
    RoutePlan,
    RouterDecision,
    Source,
    TokenUsage,
    mask_pii,
)


def _task(agent, text="do it", required=True):
    return {"agent": agent, "task": text, "required": required}


def _decision(**overrides):
    base = {
        "action": "execute",
        "intent": "x",
        "language": "en",
        "reason": "r",
        "plan": {"steps": [["knowledge"]], "tasks": [_task("knowledge")]},
        "missing_information": None,
        "other_merchant": "none",
        "handoff_intent": "none",
    }
    base.update(overrides)
    return base


def test_valid_two_step_plan():
    plan = RoutePlan.model_validate(
        {
            "steps": [["customer_support"], ["knowledge"]],
            "tasks": [_task("customer_support"), _task("knowledge")],
        }
    )
    assert plan.task_for("knowledge").agent == "knowledge"


def test_valid_parallel_step():
    RoutePlan.model_validate(
        {
            "steps": [["knowledge", "customer_support"]],
            "tasks": [_task("knowledge"), _task("customer_support", required=False)],
        }
    )


@pytest.mark.parametrize(
    "steps,tasks,message",
    [
        ([], [], "1 to 2 steps"),
        ([["knowledge"], ["customer_support"], ["knowledge"]], [], "1 to 2 steps"),
        ([[]], [], "has no agent"),
        ([["knowledge"], []], [_task("knowledge")], "has no agent"),
        ([["knowledge"], ["knowledge"]], [_task("knowledge")], "more than once"),
        ([["knowledge", "knowledge"]], [_task("knowledge")], "more than once"),
        ([["knowledge"]], [_task("knowledge"), _task("customer_support")], "not in steps"),
        ([["knowledge", "customer_support"]], [_task("knowledge")], "exactly one task"),
        ([["knowledge"]], [_task("knowledge"), _task("knowledge")], "exactly one task"),
    ],
)
def test_invalid_plans(steps, tasks, message):
    with pytest.raises(ValidationError, match=message):
        RoutePlan.model_validate({"steps": steps, "tasks": tasks})


def test_empty_or_too_long_task_rejected():
    with pytest.raises(ValidationError):
        RoutePlan.model_validate({"steps": [["knowledge"]], "tasks": [_task("knowledge", "  ")]})
    with pytest.raises(ValidationError):
        RoutePlan.model_validate(
            {"steps": [["knowledge"]], "tasks": [_task("knowledge", "x" * 501)]}
        )


def test_execute_without_plan_rejected():
    with pytest.raises(ValidationError, match="requires a plan"):
        RouterDecision.model_validate(_decision(plan=None))


def test_execute_with_missing_information_rejected():
    with pytest.raises(ValidationError):
        RouterDecision.model_validate(_decision(missing_information="what"))


def test_clarify_without_missing_information_rejected():
    with pytest.raises(ValidationError, match="requires missing_information"):
        RouterDecision.model_validate(_decision(action="clarify", plan=None))


def test_clarify_with_plan_rejected():
    with pytest.raises(ValidationError):
        RouterDecision.model_validate(_decision(action="clarify", missing_information="what"))


def test_valid_clarify():
    d = RouterDecision.model_validate(
        _decision(action="clarify", plan=None, missing_information="the topic")
    )
    assert d.plan is None


def test_unknown_agent_and_language_rejected():
    # Spec 003 (research R10): `escalation` is now a valid agent; an unknown name still fails
    with pytest.raises(ValidationError):
        RouterDecision.model_validate(_decision(language="fr"))
    with pytest.raises(ValidationError):
        RoutePlan.model_validate({"steps": [["billing"]], "tasks": [_task("billing")]})


def test_escalation_is_a_valid_agent():
    plan = RoutePlan.model_validate({"steps": [["escalation"]], "tasks": [_task("escalation")]})
    assert plan.task_for("escalation").agent == "escalation"


def test_router_schema_has_no_defaults():
    schema = RouterDecision.model_json_schema()
    assert set(schema["required"]) == {
        "action",
        "intent",
        "language",
        "reason",
        "plan",
        "missing_information",
        "other_merchant",
        "handoff_intent",
    }


def test_valid_decline():
    d = RouterDecision.model_validate(
        _decision(
            action="decline",
            intent="other_merchant_data",
            plan=None,
            other_merchant="data_request",
        )
    )
    assert d.plan is None and d.missing_information is None


def test_decline_with_plan_rejected():
    with pytest.raises(ValidationError, match="action 'decline' requires plan to be null"):
        RouterDecision.model_validate(_decision(action="decline", other_merchant="data_request"))


def test_decline_with_missing_information_rejected():
    with pytest.raises(ValidationError, match="missing_information to be null"):
        RouterDecision.model_validate(
            _decision(action="decline", plan=None, missing_information="what")
        )


def test_missing_other_merchant_rejected():
    data = _decision()
    del data["other_merchant"]
    with pytest.raises(ValidationError, match="other_merchant"):
        RouterDecision.model_validate(data)


def test_unknown_other_merchant_rejected():
    with pytest.raises(ValidationError):
        RouterDecision.model_validate(_decision(other_merchant="maybe"))


def test_source_requires_absolute_url():
    with pytest.raises(ValidationError):
        Source(title="t", url="/relative", source_site="web")
    Source(title="t", url="https://site.getnet.com.br/pix/", source_site="getnet_br")


def test_token_usage_add():
    total = TokenUsage(input_tokens=1, output_tokens=2, total_tokens=3) + TokenUsage(
        input_tokens=10, output_tokens=20, total_tokens=30
    )
    assert total == TokenUsage(input_tokens=11, output_tokens=22, total_tokens=33)
    assert total + None == total


def test_unknown_merchant_context_has_no_status():
    MerchantContext(exists=False)
    with pytest.raises(ValidationError):
        MerchantContext(exists=False, account_status="active")


@pytest.mark.parametrize(
    "raw,leak",
    [
        ("CPF 123.456.789-09 please", "123.456.789-09"),
        ("cpf 12345678909", "12345678909"),
        ("CNPJ 12.345.678/0001-95", "12.345.678/0001-95"),
        ("cnpj 12345678000195", "12345678000195"),
        ("card 4111 1111 1111 1111", "4111 1111 1111 1111"),
        ("card 4111-1111-1111-1111", "4111-1111-1111-1111"),
        ("card 4111111111111111", "4111111111111111"),
    ],
)
def test_mask_pii(raw, leak):
    masked = mask_pii(raw)
    assert leak not in masked


def test_mask_pii_keeps_card_last4_dates_and_nested():
    # Spec 002 (FR-013): the masked forms keep the last digits; mask_pii is now the shared
    # guardrails.pii.mask_data
    assert mask_pii("4111111111111111") == "**** 1111"
    assert mask_pii("2026-12-06") == "2026-12-06"
    assert mask_pii({"a": ["12.345.678/0001-95"], "n": 3}) == {"a": ["**.***.***/****-95"], "n": 3}


def test_mask_pii_validates_before_masking():
    # Spec 002 (FR-011, US2 AS5): a number that fails its check digits is not masked
    assert mask_pii("CPF 123.456.789-00") == "CPF 123.456.789-00"
    assert mask_pii("CPF 123.456.789-09") == "CPF ***.***.***-09"


# --- Spec 003: handoff_intent and acknowledge (research R4, rules 9 and 10) ---------------------


def _acknowledge(**overrides):
    return _decision(action="acknowledge", plan=None, handoff_intent="unresolved", **overrides)


def test_missing_handoff_intent_rejected():
    data = _decision()
    del data["handoff_intent"]
    with pytest.raises(ValidationError, match="handoff_intent"):
        RouterDecision.model_validate(data)


def test_unknown_handoff_intent_rejected():
    with pytest.raises(ValidationError):
        RouterDecision.model_validate(_decision(handoff_intent="maybe"))


def test_valid_acknowledge():
    d = RouterDecision.model_validate(_acknowledge())
    assert d.action == "acknowledge" and d.plan is None and d.missing_information is None


def test_acknowledge_with_plan_rejected():
    data = _acknowledge()
    data["plan"] = _decision()["plan"]
    with pytest.raises(ValidationError, match="action 'acknowledge' requires plan to be null"):
        RouterDecision.model_validate(data)


def test_acknowledge_with_missing_information_rejected():
    with pytest.raises(ValidationError, match="acknowledge"):
        RouterDecision.model_validate(_acknowledge(missing_information="what"))


@pytest.mark.parametrize(
    "intent", ["none", "explicit_request", "confirmation", "status", "negative"]
)
def test_acknowledge_needs_unresolved_intent(intent):
    data = _acknowledge()
    data["handoff_intent"] = intent
    with pytest.raises(ValidationError, match="handoff_intent 'unresolved'"):
        RouterDecision.model_validate(data)


@pytest.mark.parametrize("intent", ["explicit_request", "status"])
def test_execute_handoff_request_without_escalation_rejected(intent):
    with pytest.raises(ValidationError, match="escalation"):
        RouterDecision.model_validate(_decision(handoff_intent=intent))


@pytest.mark.parametrize("intent", ["explicit_request", "status"])
def test_execute_handoff_request_with_escalation_accepted(intent):
    plan = {
        "steps": [["customer_support", "escalation"]],
        "tasks": [_task("customer_support"), _task("escalation", required=False)],
    }
    d = RouterDecision.model_validate(_decision(plan=plan, handoff_intent=intent))
    assert d.plan is not None and d.plan.task_for("escalation").agent == "escalation"


@pytest.mark.parametrize("intent", ["explicit_request", "status"])
def test_clarify_with_handoff_intent_is_not_rule_10(intent):
    """Rule 10 only binds `execute`; a clarify keeps its 001 shape."""
    RouterDecision.model_validate(
        _decision(action="clarify", plan=None, missing_information="x", handoff_intent=intent)
    )
