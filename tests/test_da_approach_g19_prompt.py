"""G19 L7 / G19-8: the prompt states every list limit, and the numbers come from the constants."""

import re

import pytest

from agents.da_approach_agent import build_prompt
from agents.da_approach_checks import CHANGE, PROPOSE, SETTLE
from pydantic_classes import da_approach_models as models
from tests.test_da_approach_agent import context


def _rendered_limits(seed_rulebook, call=PROPOSE) -> str:
    prompt = build_prompt(call, context(seed_rulebook))
    assert "{{list_limits}}" not in prompt
    return prompt


@pytest.mark.parametrize(
    ("pattern", "constant"),
    [
        (r"files: at most (\d+)", models.FILE_COUNT_LIMIT),
        (r"reuses on one file: at most (\d+)", models.REUSE_COUNT_LIMIT),
        (r"needs_people: at most (\d+)", models.NEEDS_PEOPLE_LIMIT),
        (r"reuse_decisions: at most (\d+)", models.REUSE_DECISION_LIMIT),
        (r"design_choices: at most (\d+)", models.DESIGN_CHOICE_LIMIT),
        (r"each with \d+ to (\d+) options", models.OPTION_COUNT_MAX),
        (r"each with (\d+) to \d+ options", models.OPTION_COUNT_MIN),
        (r"libraries: at most (\d+)", models.LIBRARY_COUNT_LIMIT),
    ],
)
def test_every_list_limit_in_the_prompt_equals_its_constant(seed_rulebook, pattern, constant):
    for call in (PROPOSE, SETTLE, CHANGE):
        prompt = _rendered_limits(seed_rulebook, call)
        found = re.search(pattern, prompt)
        assert found, pattern
        assert int(found.group(1)) == constant


def test_the_prompt_follows_a_changed_constant(seed_rulebook, monkeypatch):
    import agents.da_approach_agent as agent

    monkeypatch.setattr(agent, "FILE_COUNT_LIMIT", 99)
    assert "files: at most 99" in _rendered_limits(seed_rulebook)
