"""Fix G33 step 1 (Z1 to Z5): pin today's results of every reader that G33 changes.

These pass on the untouched code. The two-object case for read_json_object records today's
first-object result: G33 R3 changes it on purpose in step 2 and edits that one test.
"""

import json

import pytest

from agents.da_approach_agent import NOT_JSON, ApproachContext, load_json
from agents.da_approach_agent import parse_reply as approach_parse
from agents.da_approach_checks import PROPOSE
from agents.da_build_checks import clean_code_reply
from agents.da_discover_agent import parse_reply as discover_parse
from agents.da_reply_reader import read_json_object
from agents.da_understand_agent import parse_reply as understand_parse
from agents.da_understand_assume import ASSUME_FAILED, AssumeError, ask_assumptions
from pydantic_classes.da_request_record_models import RequestRecord
from tests.da_approach_samples import good_plan, sample_discovery, sample_record
from tests.da_stub_client import StubClient, stub_reply

NOT_JSON_NOTE = "The reply was not valid JSON. Reply with JSON only."


def variants(good: str) -> dict[str, str]:
    """The reply shapes that parse today, all holding the same JSON."""
    return {
        "plain": good,
        "fenced": f"```json\n{good}\n```",
        "think": f"<think>Let me {{think}}.</think>\n\n{good}",
        "closing_only": f"I reasoned a lot.\n</think>\n{good}",
    }


def cut_off(good: str) -> str:
    return good[: len(good) // 2]


def all_cases(good: str) -> list[str]:
    return [*variants(good).values()]


# --- Understand ---

UNDERSTAND = json.dumps(stub_reply({"title": "Add Excel uploads"}, hint="Next?"))


@pytest.fixture
def record():
    return RequestRecord(request_id="CVDA-2026-0001", rulebook_version=1)


@pytest.mark.parametrize("text", all_cases(UNDERSTAND))
def test_understand_reads_today_s_shapes(text, record):
    reply, problems = understand_parse(text, record, "")

    assert problems == []
    assert reply.updates == {"title": "Add Excel uploads"}


def test_understand_cut_off_reply_is_not_json(record):
    assert understand_parse(cut_off(UNDERSTAND), record, "") == (None, [NOT_JSON_NOTE])


# --- Understand assumptions ---

CASE = {"text": "t", "given": "g", "when": "w", "then": "x"}
ASSUMED = json.dumps({"assumptions": [CASE]})


@pytest.mark.parametrize("text", all_cases(ASSUMED))
def test_assumptions_read_today_s_shapes(text, record):
    cases = ask_assumptions(StubClient(text), ["Q?"], record)

    assert [c.text for c in cases] == ["t"]


def test_assumptions_cut_off_reply_fails_with_the_plain_message(record):
    with pytest.raises(AssumeError, match="") as caught:
        ask_assumptions(StubClient(cut_off(ASSUMED)), ["Q?"], record)

    assert str(caught.value) == ASSUME_FAILED


# --- Approach: load_json and parse_reply ---


@pytest.mark.parametrize("text", all_cases(json.dumps({"a": 1})))
def test_approach_load_json_reads_today_s_shapes(text):
    assert load_json(text) == {"a": 1}


def test_approach_load_json_cut_off_is_the_marker():
    assert load_json('{"a": 1, "b"') is NOT_JSON


def context(seed_rulebook):
    return ApproachContext(
        charter=seed_rulebook.charter,
        record=sample_record(),
        discovery=sample_discovery(),
        policy=seed_rulebook.policy,
    )


@pytest.mark.parametrize("text", all_cases(json.dumps(good_plan())))
def test_approach_parse_reply_reads_today_s_shapes(text, seed_rulebook):
    reply, problems = approach_parse(text, context(seed_rulebook), PROPOSE, set())

    assert reply is not None and problems == []


def test_approach_parse_reply_cut_off_is_not_json(seed_rulebook):
    text = cut_off(json.dumps(good_plan()))

    assert approach_parse(text, context(seed_rulebook), PROPOSE, set()) == (None, [NOT_JSON_NOTE])


# --- Discover ---

DISCOVER = json.dumps({"findings": [], "limitations": ["Only one folder was searched."]})


@pytest.mark.parametrize("text", all_cases(DISCOVER))
def test_discover_reads_today_s_shapes(text):
    reply, problems = discover_parse(text, set())

    assert reply is not None and problems == []
    assert reply.limitations == ["Only one folder was searched."]


def test_discover_cut_off_reply_is_not_json():
    assert discover_parse(cut_off(DISCOVER), set()) == (None, [NOT_JSON_NOTE])


# --- the forgiving reader ---


@pytest.mark.parametrize("text", all_cases(json.dumps({"a": 1})))
def test_read_json_object_reads_today_s_shapes(text):
    assert read_json_object(text) == {"a": 1}


def test_read_json_object_cut_off_is_none():
    assert read_json_object('{"a": 1, "b"') is None


def test_read_json_object_with_words_around_the_json():
    assert read_json_object('Sure, here it is: {"a": "}"} Hope that helps.') == {"a": "}"}


def test_read_json_object_two_objects_gives_the_first_today():
    # G33 R3 changes this on purpose in step 2: the last object will win.
    assert read_json_object('{"note": "x"} then {"a": 1}') == {"note": "x"}


# --- Build code replies ---


@pytest.mark.parametrize(
    "text",
    [
        "x = 1\n",
        "```python\nx = 1\n```",
        "<think>hmm</think>\n```python\nx = 1\n```",
        "I reasoned.\n</think>\nx = 1",
    ],
)
def test_clean_code_reply_reads_today_s_shapes(text):
    assert clean_code_reply(text) == "x = 1\n"


def test_clean_code_reply_keeps_a_cut_off_fence_and_empty_text():
    assert clean_code_reply("```python\nx = 1") == "```python\nx = 1\n"
    assert clean_code_reply("") == ""
