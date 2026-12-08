"""Router decision rules 9 to 12 and the history-only ids (spec 003 research R4)."""

import pytest
from pydantic import ValidationError

from getnet_assistant.graph.router import (
    CONFIRMATION_MISSING,
    apply_context_rules,
    apply_handoff_rules,
)
from getnet_assistant.graph.state import RouterDecision
from tests.fakes.decisions import acknowledge, clarify, decline, execute

ESCALATION_TASK = "Open a handoff to a Getnet specialist with a short case summary."


def _escalation(intent: str, required: bool = False):
    return execute(
        [["escalation"]],
        {"escalation": ESCALATION_TASK},
        language="pt",
        required={"escalation": required},
        handoff_intent=intent,
    )


def _sales_and_escalation(intent: str):
    return execute(
        [["customer_support", "escalation"]],
        {"customer_support": "Read yesterday's sales.", "escalation": ESCALATION_TASK},
        language="pt",
        required={"escalation": False},
        handoff_intent=intent,
    )


# --- Rule 9 (validator) ---------------------------------------------------------------------------


def test_acknowledge_shape():
    decision = acknowledge()
    assert decision.plan is None and decision.missing_information is None
    assert decision.handoff_intent == "unresolved"
    with pytest.raises(ValidationError):
        RouterDecision.model_validate({**decision.model_dump(), "handoff_intent": "none"})


# --- Rule 10 (validator) --------------------------------------------------------------------------


@pytest.mark.parametrize("intent", ["explicit_request", "status"])
def test_execute_request_without_escalation_is_invalid(intent):
    with pytest.raises(ValidationError, match="escalation"):
        execute([["knowledge"]], {"knowledge": "x"}, handoff_intent=intent)


# --- Rule 11: confirmation ------------------------------------------------------------------------


def test_confirmation_with_offer_and_no_escalation_is_invalid():
    plan = execute([["knowledge"]], {"knowledge": "x"}, handoff_intent="confirmation")
    decision, error = apply_handoff_rules(plan, offer_in_previous_turn=True)
    assert decision is None and "escalation" in error


def test_confirmation_with_offer_as_clarify_is_invalid():
    decision, error = apply_handoff_rules(
        clarify(handoff_intent="confirmation"), offer_in_previous_turn=True
    )
    assert decision is None and error


def test_confirmation_with_offer_keeps_escalation_and_requires_it():
    decision, error = apply_handoff_rules(_escalation("confirmation"), offer_in_previous_turn=True)
    assert error is None
    assert decision.plan.task_for("escalation").required is True


def test_confirmation_without_offer_and_only_escalation_becomes_clarify():
    decision, error = apply_handoff_rules(_escalation("confirmation"), offer_in_previous_turn=False)
    assert error is None
    assert decision.action == "clarify"
    assert decision.plan is None
    assert decision.missing_information == CONFIRMATION_MISSING
    assert CONFIRMATION_MISSING == "what the merchant is confirming"
    assert decision.handoff_intent == "confirmation"
    assert decision.language == "pt"


def test_confirmation_without_offer_removes_escalation_and_keeps_the_rest():
    decision, error = apply_handoff_rules(
        _sales_and_escalation("confirmation"), offer_in_previous_turn=False
    )
    assert error is None
    assert decision.action == "execute"
    assert decision.plan.steps == [["customer_support"]]
    assert [t.agent for t in decision.plan.tasks] == ["customer_support"]


def test_confirmation_without_offer_drops_an_empty_step():
    two_steps = execute(
        [["escalation"], ["knowledge"]],
        {"escalation": ESCALATION_TASK, "knowledge": "x"},
        handoff_intent="confirmation",
    )
    decision, _ = apply_handoff_rules(two_steps, offer_in_previous_turn=False)
    assert decision.plan.steps == [["knowledge"]]


def test_confirmation_without_offer_never_forces_required():
    decision, _ = apply_handoff_rules(
        _sales_and_escalation("confirmation"), offer_in_previous_turn=False
    )
    assert all(t.agent != "escalation" for t in decision.plan.tasks)


# --- Rule 12: escalation required -----------------------------------------------------------------


@pytest.mark.parametrize("intent", ["explicit_request", "status"])
def test_request_and_status_force_required(intent):
    decision, error = apply_handoff_rules(_escalation(intent), offer_in_previous_turn=False)
    assert error is None
    assert decision.plan.task_for("escalation").required is True


@pytest.mark.parametrize("intent", ["explicit_request", "status"])
def test_forcing_required_keeps_other_tasks(intent):
    decision, _ = apply_handoff_rules(_sales_and_escalation(intent), offer_in_previous_turn=True)
    assert decision.plan.task_for("escalation").required is True
    assert decision.plan.task_for("customer_support").required is True


@pytest.mark.parametrize("intent", ["none", "negative", "unresolved"])
def test_other_intents_leave_escalation_as_written(intent):
    decision, error = apply_handoff_rules(_escalation(intent), offer_in_previous_turn=True)
    assert error is None
    assert decision.plan.task_for("escalation").required is False


@pytest.mark.parametrize(
    "decision",
    [acknowledge(), clarify(), decline(), clarify(handoff_intent="negative")],
    ids=["acknowledge", "clarify", "decline", "negative_clarify"],
)
def test_decisions_without_plan_pass_unchanged(decision):
    assert apply_handoff_rules(decision, offer_in_previous_turn=False) == (decision, None)


# --- Rules 6-8 with history-only ids --------------------------------------------------------------


def test_history_only_ids_accept_none():
    plan = execute([["customer_support"]], {"customer_support": "own sales"})
    decision, error = apply_context_rules(plan, ["cliente3003"])
    assert error is None and decision.other_merchant == "none"


def test_history_only_ids_allow_decline():
    decision, error = apply_context_rules(decline(), ["cliente3003"])
    assert error is None and decision.action == "decline"
