"""Wire the nodes into a graph. Conditional edges keep simple questions off the slow paths."""

from langgraph.graph import END, START, StateGraph

from .nodes import (
    agent,
    confirm,
    intake,
    planner,
    reviewer,
    route_after_intake,
    route_after_review,
    synthesizer,
)
from .state import AgentState


def route_after_synth(state: AgentState) -> str:
    return "end" if state["intake"]["intent"] == "chat" else "reviewer"


def build_graph(checkpointer=None):
    g = StateGraph(AgentState)
    g.add_node("intake", intake)
    g.add_node("planner", planner)
    g.add_node("agent", agent)
    g.add_node("synthesizer", synthesizer)
    g.add_node("reviewer", reviewer)
    g.add_node("confirm", confirm)  # human in the loop: pauses for the analyst's yes or no
    g.add_edge(START, "intake")
    g.add_conditional_edges("intake", route_after_intake,
                            {"planner": "planner", "agent": "agent", "synthesizer": "synthesizer", "end": END})
    g.add_edge("planner", "agent")
    g.add_edge("agent", "synthesizer")
    g.add_conditional_edges("synthesizer", route_after_synth, {"reviewer": "reviewer", "end": END})
    g.add_conditional_edges("reviewer", route_after_review,
                            {"synthesizer": "synthesizer", "agent": "agent", "confirm": "confirm", "end": END})
    g.add_edge("confirm", END)
    return g.compile(checkpointer=checkpointer)
