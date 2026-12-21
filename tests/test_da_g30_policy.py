"""G30 step 2a: the agent standard fields in the Policy, their checks and the seeds."""

import pytest

from pydantic_classes.da_rulebook_models import Policy, Rulebook, find_rulebook_problems


def problems_with(seed_rulebook, **changes):
    policy = seed_rulebook.policy.model_copy(update=changes)
    return find_rulebook_problems(seed_rulebook.model_copy(update={"policy": policy}))


def test_the_home_seed_has_the_standard_on_with_harbour_values(seed_rulebook):
    policy = seed_rulebook.policy

    assert policy.agent_standard_on is True
    assert policy.agent_workflow_files == ["src/harbour_flows/*/flow_*.py"]
    assert policy.agent_state_class == "HarbourState"
    assert policy.agent_llm_call == "harbour_tools.ask_model"
    assert find_rulebook_problems(seed_rulebook) == []


def test_an_old_version_without_the_fields_loads_with_the_standard_off(seed_rulebook):
    old = seed_rulebook.model_dump(mode="json")
    for name in [n for n in old["policy"] if n.startswith("agent_")]:
        del old["policy"][name]

    loaded = Rulebook.model_validate(old)

    assert loaded.policy.agent_standard_on is False
    assert loaded.policy.agent_synthesizer == "ANSWER_WRITER"


def test_the_policy_default_is_off():
    assert Policy.model_fields["agent_standard_on"].default is False


@pytest.mark.parametrize(
    ("changes", "words"),
    [
        ({"agent_workflow_files": ["a/*.py", "A/*.py"]}, "Workflow files lists the same item"),
        ({"agent_step_files": ["a/*.py", " "]}, "Step files has an empty line"),
        ({"agent_result_keys": ["x", "x"]}, "Per-agent result keys lists the same item"),
        ({"agent_state_class": "formats.State"}, "State class must be a plain name"),
        ({"agent_workflow_files": []}, "Workflow files and Step files are filled"),
        ({"agent_step_files": []}, "Workflow files and Step files are filled"),
        ({"agent_workflow_files": ["/abs/*.py"]}, "Workflow files must be a path under src"),
        ({"agent_step_files": ["a/../b/*.py"]}, "Step files must be a path under src"),
        ({"agent_list_file": "src\\configs\\x.yaml"}, "Agent list file must be a path under src"),
    ],
)
def test_bad_agent_standard_values_are_reported_in_plain_words(seed_rulebook, changes, words):
    assert any(words in problem for problem in problems_with(seed_rulebook, **changes))


def test_empty_patterns_are_fine_when_the_standard_is_off(seed_rulebook):
    found = problems_with(seed_rulebook, agent_standard_on=False, agent_workflow_files=[])

    assert found == []
