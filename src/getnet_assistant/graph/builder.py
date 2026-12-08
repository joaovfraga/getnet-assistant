"""Graph assembly: input guard, router, dispatch, parallel step agents, advance, personality."""

from __future__ import annotations

from functools import cache

from langgraph.graph import END, START, StateGraph

from getnet_assistant.agents.customer_support import customer_support_node
from getnet_assistant.agents.escalation import escalation_node
from getnet_assistant.agents.knowledge import knowledge_node
from getnet_assistant.agents.personality import personality_node
from getnet_assistant.graph.context import RunContext
from getnet_assistant.graph.dispatch import advance_node, dispatch
from getnet_assistant.graph.input_guard import after_input_guard, input_guard_node
from getnet_assistant.graph.router import router_node
from getnet_assistant.graph.state import GraphState

SPECIALISTS = {
    "knowledge": knowledge_node,
    "customer_support": customer_support_node,
    "escalation": escalation_node,
}


def build_graph(advance=advance_node):
    """Compile the graph. `advance` is injectable so tests can count its runs."""
    graph = StateGraph(GraphState, context_schema=RunContext)
    graph.add_node("input_guard", input_guard_node)
    graph.add_node("router", router_node)
    for name, node in SPECIALISTS.items():
        graph.add_node(name, node)
    graph.add_node("advance", advance)
    graph.add_node("personality", personality_node)

    targets = [*SPECIALISTS, "personality"]
    graph.add_edge(START, "input_guard")
    graph.add_conditional_edges("input_guard", after_input_guard, ["router", "personality"])
    graph.add_conditional_edges("router", dispatch, targets)
    for name in SPECIALISTS:
        graph.add_edge(name, "advance")
    graph.add_conditional_edges("advance", dispatch, targets)
    graph.add_edge("personality", END)
    return graph.compile()


@cache
def compiled_graph():
    """The production graph, compiled once."""
    return build_graph()
