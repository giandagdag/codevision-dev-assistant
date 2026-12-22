from harbour_flows import formats
from harbour_flows.harbour_graph_stub import START, StateGraph
from harbour_steps.rate import step_check


class RateCheckFlow:
    def __init__(self):
        self.graph = self._build_graph()

    def _build_graph(self):
        graph = StateGraph(formats.HarbourState)
        graph.add_node("RATE_CHECK", step_check.run)
        graph.add_edge(START, "RATE_CHECK")
        return graph.compile()

    def run(self, state):
        return self.graph.invoke(state)
