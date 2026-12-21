from harbour_flows import formats
from harbour_flows.harbour_graph_stub import START, StateGraph
from harbour_steps.rate import step_lookup


class RateLookupFlow:
    def __init__(self):
        self.graph = self._build_graph()

    def _build_graph(self):
        graph = StateGraph(formats.HarbourState)
        graph.add_node("RATE_LOOKUP", step_lookup.run)
        graph.add_edge(START, "RATE_LOOKUP")
        return graph.compile()

    def run(self, state):
        return self.graph.invoke(state)
