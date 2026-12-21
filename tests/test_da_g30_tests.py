"""G30 step 8: how the Tester is told to test an agent (T1); the model must be faked (T2)."""

import pytest

from agents.da_agent_tests import agent_test_guide, fake_call_problems
from agents.da_build_checks import find_test_file_problems
from agents.da_tester_agent import build_plan_prompt
from pydantic_classes.da_build_models import Contract, ContractFile
from tests.da_approach_samples import sample_record

FLOW = "src/harbour_flows/rate/flow_rate.py"
CALL = "harbour_tools.ask_model"
PATCHED = 'from unittest import mock\n\nmock.patch("harbour_tools.ask_model")\n'


@pytest.fixture
def on(seed_rulebook):
    return seed_rulebook.policy.model_copy(update={"agent_standard_on": True})


def test_guide_names_the_settings(on):
    guide = agent_test_guide(on, [FLOW])

    assert "step_results, answer_parts" in guide
    assert "question, answer" in guide
    assert f"`{CALL}`" in guide and "<<" not in guide


def test_guide_is_empty_when_off_or_no_agent_file(on):
    off = on.model_copy(update={"agent_standard_on": False})

    assert agent_test_guide(off, [FLOW]) == ""
    assert agent_test_guide(on, ["src/agents/plain.py"]) == ""


def test_plan_prompt_is_unchanged_without_a_guide(on):
    record = sample_record()
    plain = build_plan_prompt(record, [])

    assert build_plan_prompt(record, [], "") == plain
    assert build_plan_prompt(record, [], agent_test_guide(on, [FLOW])).startswith(plain)


def test_g30_10_a_test_without_the_patch_is_a_problem():
    assert fake_call_problems("x = 1\n", CALL) == [
        "Agent tests must fake harbour_tools.ask_model, so tests never reach the real model."
    ]


@pytest.mark.parametrize("text", [
    PATCHED,
    '@patch("harbour_tools.ask_model", return_value="x")\ndef t(): pass\n',
    'patch.object(harbour_tools, "ask_model")\n',
    '@mock.patch(\n    "harbour_tools.ask_model"\n)\ndef t(): pass\n',
])
def test_a_patch_of_the_call_is_accepted(text):
    assert fake_call_problems(text, CALL) == []


def test_no_call_set_means_no_check():
    assert fake_call_problems("x = 1\n", "") == []


def test_the_build_tests_prompt_gets_the_guide_only_for_an_agent_plan(seed_rulebook):
    from agents.da_build_agent import build_tests_prompt
    from tests.da_build_play import make_context

    context = make_context(seed_rulebook, agent_standard_on=True)
    contract = Contract(files=[ContractFile(path=FLOW, items=[])])
    plain = build_tests_prompt(context, contract)
    context.approach.plan.files[0].path = FLOW
    guided = build_tests_prompt(context, contract)

    assert guided.startswith(plain[:200]) and guided != plain
    assert CALL in guided and CALL not in plain


def test_find_test_file_problems_only_checks_when_asked(on):
    contract = Contract(files=[ContractFile(path=FLOW, items=[])])

    plain = find_test_file_problems("x = 1\n", [], contract, on)
    asked = find_test_file_problems("x = 1\n", [], contract, on, CALL)

    assert asked == [*plain, fake_call_problems("x = 1\n", CALL)[0]]
