"""Fix G40 Part D: a cut-off JSON reply in every other AI call (D3, T13).

`TRAP` is what the forgiving readers fell for: a small complete object, and then the real answer
that stops half way. It parses, so only the mark and the open brackets tell that it was cut.
"""

import json

import pytest

from agents.da_admin_tagger import _tag_one
from agents.da_approach_agent import ApproachContext, generate_approach
from agents.da_approach_checks import PROPOSE
from agents.da_capability_suggest import NamedGroup, ai_merge, name_group
from agents.da_code_clusters import Group
from agents.da_cut_reply import CUT_NOTE
from agents.da_discover_agent import summarise_hits
from agents.da_llm_client import LLMReply
from agents.da_merge_criteria import FAILED_MESSAGE, propose_merge
from agents.da_tester_agent import draft_test_case, write_test_plan
from agents.da_understand_agent import interpret
from pydantic_classes.da_request_record_models import RequestRecord
from tests.da_approach_samples import good_plan, good_test_plan, sample_discovery, sample_record
from tests.da_stub_client import stub_reply
from tests.test_da_discover_agent import demo_hits, good_reply
from tests.test_da_discover_agent import record as discover_record
from tests.test_da_g36_merge import CRITERIA, GAP, GOOD, REQUEST

TWICE = "The AI's answer was cut off at its length limit, twice. Raise DA_ONPREM_MAX_TOKENS."


class Cut:
    """Gives the listed (text, cut) replies one by one and keeps the prompts."""

    model = "m"

    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def complete(self, prompt, system=None):
        self.prompts.append(prompt)
        text, cut = self.replies.pop(0)
        return LLMReply(text=text, provider="fake", model="m", cut=cut)


class Place:
    """What the calls below need besides the client."""

    def __init__(self, settings, rulebook, folder):
        self.settings, self.rulebook, self.folder = settings, rulebook, folder
        (folder / "m0.py").write_text("x = 1\n", encoding="utf-8")


@pytest.fixture
def place(make_settings, seed_rulebook, tmp_path):
    return Place(make_settings(), seed_rulebook, tmp_path)


# --- the calls that try twice ---


def _interpret(client, place):
    record = RequestRecord(request_id="CVDA-2026-0001", rulebook_version=1)
    return interpret(client, "What?", "Excel", record, place.rulebook.charter, 1, "Excel")


def _approach(client, place):
    context = ApproachContext(
        charter=place.rulebook.charter, record=sample_record(), discovery=sample_discovery(),
        policy=place.rulebook.policy,
    )  # fmt: skip
    return generate_approach(client, PROPOSE, context)


def _plan(client, place):
    return write_test_plan(client, sample_record(), [], "")


def _case(client, place):
    return draft_test_case(client, sample_record(), [], [], "blank", "")


def _discover(client, place):
    return summarise_hits(client, discover_record(), demo_hits())


def _merge(client, place):
    return propose_merge(place.settings, REQUEST, GAP, CRITERIA, "", client)


def _tag(client, place):
    return _tag_one("m0.py", place.folder, place.rulebook.policy.capabilities, client)


def _name(client, place):
    return name_group(Group(("md/a.py", "md/b.py"), ("md",), 4, 1), {}, client)


def _join(client, place):
    groups = [NamedGroup(n, "d", (f"{n}.py",), "high", ("md",), 1, 0) for n in ("Alpha", "Beta")]
    return ai_merge(groups, {}, client)


CASE = {"case": {"criterion_id": "AC-2", "given": "a blank workbook",
                 "expect": "the file is rejected as empty"}}  # fmt: skip
TAG = {"summary": "Does a thing.", "capability": "none", "confidence": "high", "reason": "ok"}
NAME = {"name": "Markdown export", "description": "Writes files", "confidence": "high"}
JOIN = {"merges": [{"names": ["Alpha", "Beta"], "name": "Both", "description": "d"}]}

# name: (the call, a good reply, was the reply used?)
TWO_TRIES = {
    "understand": (_interpret, stub_reply({"title": "Excel"}), lambda r: r.ok),
    "discover": (_discover, good_reply(), lambda r: r.summary_source == "ai"),
    "approach": (_approach, good_plan(), lambda r: r.ok),
    "test plan": (_plan, good_test_plan(), lambda r: r.ok),
    "test case": (_case, CASE, lambda r: r.ok),
    "merge criteria": (_merge, {"criterion": "AC-3", "text": GOOD}, lambda r: not r.message),
    "merge, no match": (_merge, {"no_match": True}, lambda r: r.message != FAILED_MESSAGE),
    "tagger": (_tag, TAG, lambda r: r[0] is not None),
    "group name": (_name, NAME, lambda r: r is not None),
    "group merge": (_join, JOIN, lambda r: [g.name for g in r] == ["Both"]),
}
CALLS = TWO_TRIES


def _trap(good) -> tuple[str, bool]:
    return json.dumps(good) + '\n{"more": [{"text": "half a sent', True


@pytest.mark.parametrize("name", CALLS)
def test_t13_a_cut_reply_is_asked_again_and_the_whole_one_is_used(place, name):
    call, good, used = CALLS[name]
    client = Cut(_trap(good), (json.dumps(good), False))

    assert used(call(client, place))
    assert len(client.prompts) == 2 and client.prompts[1] == client.prompts[0] + CUT_NOTE


@pytest.mark.parametrize("name", CALLS)
def test_a_reply_that_is_cut_twice_is_not_used_and_not_asked_a_third_time(place, name):
    call, good, used = CALLS[name]
    client = Cut(_trap(good), _trap(good), (json.dumps(good), False))

    assert not used(call(client, place))
    assert len(client.prompts) == 2


@pytest.mark.parametrize("name", CALLS)
def test_t13_a_complete_json_reply_that_is_marked_as_cut_is_used(place, name):
    call, good, used = CALLS[name]
    client = Cut((json.dumps(good), True))

    assert used(call(client, place)) and len(client.prompts) == 1


@pytest.mark.parametrize("name", ["understand", "approach", "test plan", "test case"])
def test_the_person_reads_that_the_reply_was_cut(place, name):
    call, good, _ = CALLS[name]

    result = call(Cut(_trap(good), _trap(good)), place)

    assert result.message == TWICE and result.attempts == 2
    assert result.problems == ["The reply was cut off at the length limit."]


def test_a_bad_reply_after_a_cut_one_keeps_todays_message(place):
    """Only the last reply decides what is said."""
    good = stub_reply({"title": "Excel"})

    result = _interpret(Cut(_trap(good), ("no json", False)), place)

    assert not result.ok and result.message.startswith("I couldn't process that answer.")
