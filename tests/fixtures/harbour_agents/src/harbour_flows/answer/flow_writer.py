from harbour_flows import formats
from harbour_flows.harbour_graph_stub import START, StateGraph
from harbour_steps.answer import step_writer


class AnswerWriterFlow:
    def __init__(self):
        self.graph = self._build_graph()

    def _build_graph(self):
        graph = StateGraph(formats.HarbourState)
        graph.add_node("ANSWER_WRITER", step_writer.run)
        graph.add_edge(START, "ANSWER_WRITER")
        return graph.compile()

    def run(self, state):
        return self.graph.invoke(state)
