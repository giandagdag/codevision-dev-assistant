"""Deliberately broken workflow for the tests: it has no run method."""

from harbour_flows import formats
from harbour_flows.harbour_graph_stub import START, StateGraph


class BrokenFlow:
    def __init__(self):
        self.graph = self._build_graph()

    def _build_graph(self):
        graph = StateGraph(formats.HarbourState)
        graph.add_node("BROKEN", print)
        graph.add_edge(START, "BROKEN")
        return graph.compile()
