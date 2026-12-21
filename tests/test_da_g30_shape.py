"""G30 step 4: the workflow shape check (A11, S1 to S5) and the S7, S8 warnings."""

import pytest

from agents import da_build_checks as checks
from pydantic_classes.da_build_models import Contract, ContractFile

PATH = "src/harbour_flows/rate/flow_rate.py"

GOOD = '''
from langgraph.graph import START, StateGraph

from harbour_steps.rate import step_rate
from harbour_flows import formats


class RateFlow:
    def __init__(self):
        self.graph = self._build_graph()

    def _build_graph(self):
        graph = StateGraph(formats.HarbourState)
        graph.add_node("RATE_CHECK", step_rate.run)
        graph.add_edge(START, "RATE_CHECK")
        compiled = graph.compile()
        return compiled

    def run(self, state):
        return self.graph.invoke(state)
'''


@pytest.fixture
def policy(seed_rulebook):
    folders = [*seed_rulebook.policy.allowed_folders, "src/harbour_flows/rate"]
    return seed_rulebook.policy.model_copy(
        update={"agent_standard_on": True, "allowed_folders": folders,
                "approved_libraries": [*seed_rulebook.policy.approved_libraries, "langgraph"]}
    )


def layer_a(policy, text, path=PATH):
    contract = Contract(files=[ContractFile(path=path, items=[])])
    context = checks.LayerAContext(
        planned_paths=[path], policy=policy, contract=contract,
        codevision_modules={"harbour_steps", "harbour_flows", "langgraph"},
    )
    return checks.check_layer_a({path: text}, context)


def a11(policy, text):
    result = layer_a(policy, text)
    assert [p.code for p in result.problems if p.code != "A11"] == [], result.problems
    return [p.text for p in result.problems if p.code == "A11"]


def test_g30_3_a_correct_workflow_has_no_a11(policy):
    result = layer_a(policy, GOOD)

    assert result.problems == []
    assert result.warnings == []


def test_g30_2_no_run_method_is_a11_naming_the_class(policy):
    found = a11(policy, GOOD.replace("def run(", "def go("))

    assert len(found) == 1
    assert "RateFlow" in found[0] and "`run(self" in found[0]


def test_s1_no_class(policy):
    assert a11(policy, "def f():\n    return 1\n") == [
        "This is a workflow file, so it needs a workflow class."
    ]


def test_s2_init_does_not_set_the_graph(policy):
    found = a11(policy, GOOD.replace("self.graph = self._build_graph()", "self.x = 1"))

    assert len(found) == 1 and "self.graph = self._build_graph()" in found[0]


def test_s3_wrong_state_class_missing_start_and_no_compile(policy):
    bad = (
        GOOD.replace("HarbourState", "OtherState")
        .replace("graph.add_edge(START", "graph.add_edge(\"A\"")
        .replace("compiled = graph.compile()", "compiled = graph")
    )

    found = a11(policy, bad)

    assert len(found) == 3
    assert "HarbourState" in found[0] and "add_edge(START" in found[1] and ".compile()" in found[2]


def test_s3_direct_compile_return_is_fine(policy):
    direct = GOOD.replace(
        "compiled = graph.compile()\n        return compiled", "return graph.compile()"
    )

    assert a11(policy, direct) == []


def test_s4_non_literal_and_duplicate_node_names(policy):
    bad = GOOD.replace(
        'graph.add_node("RATE_CHECK", step_rate.run)',
        'graph.add_node("RATE_CHECK", step_rate.run)\n'
        '        graph.add_node("RATE_CHECK", step_rate.run)\n'
        "        graph.add_node(NAME, step_rate.run)",
    )

    found = a11(policy, bad)

    assert len(found) == 2
    assert "already used" in found[0] and "must be a text" in found[1]


def test_s5_run_must_return_the_graph_invoke(policy):
    found = a11(policy, GOOD.replace("return self.graph.invoke(state)", "return state"))

    assert len(found) == 1 and "self.graph.invoke(state)" in found[0]


def test_s6_every_missing_piece_is_its_own_problem(policy):
    found = a11(policy, "class RateFlow:\n    pass\n")

    assert len(found) >= 3 and all("RateFlow" in text for text in found)


def test_s7_s8_warnings_do_not_fail_the_round(policy):
    text = GOOD.replace("step_rate.run)", "local_step)").replace(
        "        compiled = graph.compile()",
        "        print(graph)\n        compiled = graph.compile()",
    ) + "\n\ndef local_step(state):\n    return {}\n"

    result = layer_a(policy, text)

    assert result.problems == []
    assert sorted(w.text.split(": ", 1)[1][:20] for w in result.warnings) == [
        "Graph printing is fo",
        "`local_step` is defi",
    ]


def test_standard_off_checks_nothing(policy):
    off = policy.model_copy(update={"agent_standard_on": False})

    assert layer_a(off, "class RateFlow:\n    pass\n").problems == []


def test_a_non_workflow_file_is_not_checked(policy):
    path = "src/agents/rate_helper.py"
    result = layer_a(policy, "class A:\n    pass\n", path)

    assert [p.code for p in result.problems] == []
