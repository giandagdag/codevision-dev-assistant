"""G30 step 5: the agent name from the agent list (W1) and the state write check (A12, W2 to W5).

PyYAML is missing at home, so the agent list is read through a stand-in for `load_yaml_text`.
"""

import pytest

from agents import da_agent_yaml as agent_yaml
from agents import da_build_checks as checks
from pydantic_classes.da_build_models import Contract, ContractFile

LIST_PATH = "src/configs/harbour_agents.yaml"
RATE_FLOW = "src/harbour_flows/rate/flow_rate.py"
FEE_FLOW = "src/harbour_flows/rate/flow_fee.py"
RATE_STEP = "src/harbour_steps/rate/step_rate.py"
FEE_STEP = "src/harbour_steps/rate/step_fee.py"

AGENTS = {"harbour_agents": {
    "RATE_CHECK": {"module": "harbour_flows.rate.flow_rate", "class": "RateFlow"},
    "FEE_CHECK": {"module": "harbour_flows.rate.flow_fee", "class": "FeeFlow"},
    "ANSWER_WRITER": {"module": "harbour_flows.rate.flow_answer", "class": "AnswerFlow"},
}}


def flow(step):
    return f"from harbour_steps.rate import {step}\n\n\nclass Flow:\n    pass\n"


FILES = {LIST_PATH: "agents", RATE_FLOW: flow("step_rate"), FEE_FLOW: flow("step_fee")}


@pytest.fixture(autouse=True)
def fake_yaml(monkeypatch):
    monkeypatch.setattr(agent_yaml, "load_yaml_text", lambda text: AGENTS)


@pytest.fixture
def policy(seed_rulebook):
    folders = [*seed_rulebook.policy.allowed_folders, "src/harbour_steps/rate"]
    return seed_rulebook.policy.model_copy(
        update={"agent_standard_on": True, "allowed_folders": folders}
    )


def layer_a(policy, path, text, extra=None):
    contract = Contract(files=[ContractFile(path=path, items=[])])
    context = checks.LayerAContext(
        planned_paths=[path], policy=policy, contract=contract, codevision_modules=set(),
        agent_files=FILES if extra is None else extra,
    )
    return checks.check_layer_a({path: text}, context)


def a12(result):
    return [p.text for p in result.problems if p.code == "A12"]


def test_g30_4_results_under_another_agent_name_is_a12(policy):
    text = 'def run(state):\n    return {"step_results": {"FEE_CHECK": 1}}\n'

    found = a12(layer_a(policy, RATE_STEP, text))

    assert found == ["Line 2: Results go under your own agent name, RATE_CHECK."]


def test_g30_4_own_name_is_fine(policy):
    text = 'def run(state):\n    return {"step_results": {"RATE_CHECK": 1}}\n'

    assert layer_a(policy, RATE_STEP, text).problems == []


def test_g30_4b_two_agents_in_one_folder_each_get_their_own_name(policy):
    text = 'def run(state):\n    return {"step_results": {"FEE_CHECK": 1}}\n'

    assert a12(layer_a(policy, FEE_STEP, text)) == []
    assert len(a12(layer_a(policy, RATE_STEP, text))) == 1


def test_g30_5_reserved_key_from_another_agent_is_a12(policy):
    found = a12(layer_a(policy, RATE_STEP, 'def run(state):\n    return {"answer": "x"}\n'))

    assert found == ["Line 2: Only ANSWER_WRITER may write `answer`."]


def test_the_synthesizer_may_write_a_reserved_key(policy):
    files = FILES | {RATE_FLOW: "x = 1\n",
                     "src/harbour_flows/rate/flow_answer.py": flow("step_rate")}

    result = layer_a(policy, RATE_STEP, 'def run(state):\n    return {"answer": "x"}\n', files)

    assert result.problems == []


def test_w4_a_variable_value_is_not_checked(policy):
    text = 'def run(state):\n    out = {"FEE_CHECK": 1}\n    return {"step_results": out}\n'

    assert layer_a(policy, RATE_STEP, text).problems == []


def test_w5_subscript_read_of_another_agent_is_a_warning(policy):
    text = 'def run(state):\n    return state["step_results"]["FEE_CHECK"]\n'

    result = layer_a(policy, RATE_STEP, text)

    assert result.problems == []
    assert [w.text[:7] for w in result.warnings] == ["Line 2:"]
    assert ".get(\"FEE_CHECK\", {})" in result.warnings[0].text


def test_agent_not_found_is_a_warning_and_no_a12(policy):
    text = 'def run(state):\n    return {"answer": "x"}\n'

    result = layer_a(policy, RATE_STEP, text, extra={LIST_PATH: "agents"})

    assert result.problems == []
    assert [w.text for w in result.warnings] == [
        "Agent not found in the agent list, so state writes were not checked."
    ]


def test_a_step_used_by_two_agents_is_not_checked(policy):
    files = FILES | {FEE_FLOW: flow("step_rate")}
    text = 'def run(state):\n    return {"answer": "x"}\n'

    result = layer_a(policy, RATE_STEP, text, extra=files)

    assert result.problems == [] and len(result.warnings) == 1


def test_standard_off_checks_nothing(policy):
    off = policy.model_copy(update={"agent_standard_on": False})
    text = 'def run(state):\n    return {"answer": "x"}\n'

    result = layer_a(off, RATE_STEP, text)

    assert result.problems == [] and result.warnings == []
