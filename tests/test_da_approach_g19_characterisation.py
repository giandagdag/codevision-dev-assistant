"""Fix G19 step 1 (Z2): pin today's behaviour of cut_reply, parse_reply and plain_shape_problems.

These pass on the untouched code. Tests marked "G19 changes this on purpose" pin wording or
behaviour the spec changes; the step that changes it edits that test and names the spec line.
"""

import copy
import json

import pytest
from pydantic import ValidationError

from agents.da_approach_agent import ApproachContext, parse_reply
from agents.da_approach_checks import PROPOSE
from agents.da_approach_cut import cut_reply
from agents.da_approach_reasons import plain_shape_problems
from pydantic_classes.da_approach_models import ApproachReply
from tests.da_approach_samples import good_plan, sample_discovery, sample_record


def context(seed_rulebook):
    return ApproachContext(
        charter=seed_rulebook.charter,
        record=sample_record(),
        discovery=sample_discovery(),
        policy=seed_rulebook.policy,
    )


def shape_problems(data) -> list[str]:
    with pytest.raises(ValidationError) as caught:
        ApproachReply.model_validate(cut_reply(data))
    return plain_shape_problems(caught.value)


def test_cut_reply_returns_a_non_dict_as_it_is():
    assert cut_reply(["not", "a", "dict"]) == ["not", "a", "dict"]


def test_cut_reply_cuts_long_text_and_keeps_the_uncut_text():
    data = good_plan(summary="word " * 100)

    cut = cut_reply(data)

    assert len(cut["summary"]) <= 300 and cut["summary"].endswith("…")
    assert cut["full_text"]["summary"].startswith("word word")


def test_cut_reply_never_changes_the_callers_data_and_drops_ai_labels():
    data = good_plan()
    data["labels"] = ["x"]
    before = copy.deepcopy(data)

    cut = cut_reply(data)

    assert data == before and "labels" not in cut


def test_parse_reply_accepts_a_good_plan_and_over_long_text(seed_rulebook):
    ctx = context(seed_rulebook)
    long = good_plan(summary="word " * 100)

    reply, problems = parse_reply(json.dumps(long), ctx, PROPOSE, set())

    assert reply is not None and problems == []


def test_parse_reply_says_not_json_for_text(seed_rulebook):
    reply, problems = parse_reply("no json here", context(seed_rulebook), PROPOSE, set())

    assert reply is None and problems == ["The reply was not valid JSON. Reply with JSON only."]


def test_parse_reply_cleans_four_reuses_instead_of_refusing(seed_rulebook):
    # Changed in G19 step 3 on purpose (L1, G19-1/G19-2): was refused with "has too many entries".
    data = good_plan()
    data["files"][0]["reuses"] = [1, 2, 1, 2]

    reply, problems = parse_reply(json.dumps(data), context(seed_rulebook), PROPOSE, set())

    assert reply is not None and problems == []
    assert reply.files[0].reuses == [1, 2]


def test_plain_shape_problem_for_a_missing_summary():
    data = good_plan()
    del data["summary"]

    assert shape_problems(data) == [
        "The reply has the wrong shape: The summary is missing or empty."
    ]


def test_plain_shape_problem_for_too_many_files():
    # Changed in G19 step 2 on purpose (L5, G19-6): was "The list of files has too many entries."
    data = good_plan()
    data["files"] = [
        {"path": f"src/agents/f{n}.py", "action": "create", "purpose": "x"} for n in range(13)
    ]

    assert shape_problems(data) == [
        "The reply has the wrong shape: The file list has more than 12 entries."
    ]


def test_plain_shape_problem_names_the_reused_findings():
    # Changed in G19 step 2 on purpose (L5): was "A field of file 1 has too many entries."
    # cut_reply now trims the list (step 3), so the sentence is checked on the model directly.
    data = good_plan()
    data["files"][0]["reuses"] = [1, 2, 3, 4]
    with pytest.raises(ValidationError) as caught:
        ApproachReply.model_validate(data)

    assert plain_shape_problems(caught.value) == [
        "The reply has the wrong shape: The reused findings of file 1 has more than 3 entries."
    ]
