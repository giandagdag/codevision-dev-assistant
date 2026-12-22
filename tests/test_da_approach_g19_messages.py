"""Fix G19 step 2: every list and field of the reply has plain words (L5, L6, G19-6, G19-7)."""

import json

import pytest

from agents.da_approach_agent import ApproachContext, parse_reply, retry_note
from agents.da_approach_checks import PROPOSE
from agents.da_approach_reasons import _plain_where
from pydantic_classes.da_approach_models import (
    ApproachReply,
    DesignChoice,
    NeedsPerson,
    PlannedFile,
    ReuseDecision,
)
from tests.da_approach_samples import good_plan, sample_discovery, sample_record

MODELS = (ApproachReply, PlannedFile, NeedsPerson, ReuseDecision, DesignChoice)
FIELDS = sorted({name for model in MODELS for name in model.model_fields})


@pytest.mark.parametrize("name", FIELDS)
def test_g19_7_every_field_of_the_reply_has_words(name):
    words = _plain_where((name,))

    assert "unknown" not in words and "a field" not in words.lower()


def test_unknown_entries_say_so_without_the_words_a_field():
    assert _plain_where(("surprise",)) == "an unknown entry"


def test_g19_6_thirteen_files_are_refused_with_the_limit_and_the_retry_note_says_it(seed_rulebook):
    data = good_plan()
    data["files"] = [
        {"path": f"src/agents/f{n}.py", "action": "create", "purpose": "x"} for n in range(13)
    ]
    ctx = ApproachContext(
        charter=seed_rulebook.charter,
        record=sample_record(),
        discovery=sample_discovery(),
        policy=seed_rulebook.policy,
    )

    reply, problems = parse_reply(json.dumps(data), ctx, PROPOSE, set())

    sentence = "The reply has the wrong shape: The file list has more than 12 entries."
    assert reply is None and problems == [sentence]
    assert sentence in retry_note(problems)
