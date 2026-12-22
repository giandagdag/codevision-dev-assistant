"""Tiny made-up stand-in for a graph library, so the demo needs no new library."""

START = "__start__"


class StateGraph:
    def __init__(self, state_class):
        self.state_class = state_class
        self.nodes = {}
        self.edges = []

    def add_node(self, name, function):
        self.nodes[name] = function

    def add_edge(self, source, target):
        self.edges.append((source, target))

    def compile(self):
        return self

    def invoke(self, state):
        for function in self.nodes.values():
            state = {**state, **function(state)}
        return state
