"""Fix G40 Part D: a cut-off JSON reply in every other AI call (D3, T13).

`TRAP` is what the forgiving readers fell for: a small complete object, and then the real answer
that stops half way. It parses, so only the mark and the open brackets tell that it was cut.
"""

import json

import pytest

from agents.da_admin_tagger import _tag_one
from agents.da_advice_reword import new_wording
from agents.da_advisor_agent import run_advisor
from agents.da_approach_agent import ApproachContext, generate_approach
from agents.da_approach_checks import PROPOSE
from agents.da_capability_suggest import NamedGroup, ai_merge, name_group
from agents.da_code_clusters import Group
from agents.da_cut_reply import CUT_NOTE
from agents.da_discover_agent import summarise_hits
from agents.da_gap_answer import plain_gap_answer
from agents.da_llm_client import LLMClientError, LLMReply
from agents.da_merge_criteria import FAILED_MESSAGE, propose_merge
from agents.da_rule_check_agent import run_rule_check
from agents.da_rule_impact_ai import ai_check_rule
from agents.da_safety_check import check_request
from agents.da_tagger_try import try_tagger
from agents.da_tester_agent import draft_test_case, write_test_plan
from agents.da_understand_agent import interpret
from agents.da_understand_assume import AssumeError, ask_assumptions
from pydantic_classes.da_request_record_models import RequestRecord
from tests.da_approach_samples import good_plan, good_test_plan, sample_discovery, sample_record
from tests.da_stub_client import stub_reply
from tests.test_da_discover_agent import demo_hits, good_reply
from tests.test_da_discover_agent import record as discover_record
from tests.test_da_g25_switch import ITEM
from tests.test_da_g25_switch import _record as dd_record
from tests.test_da_g36_merge import CRITERIA, GAP, GOOD, REQUEST
from tests.test_da_rule_impact_ai import RULE, StubIndex
from tests.test_da_tagger_try import _built

TWICE = "The AI's answer was cut off at its length limit, twice. Raise DA_ONPREM_MAX_TOKENS."


class Cut:
    """Gives the listed (text, cut) replies one by one and keeps the prompts."""

    model = "m"

    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def complete(self, prompt, system=None):
        self.prompts.append(prompt)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        text, cut = reply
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


# --- the calls that try once, and the safety check ---


def _assume(client, place):
    record = RequestRecord(request_id="CVDA-2026-0001", rulebook_version=1)
    try:
        return ask_assumptions(client, ["Q?"], record)
    except AssumeError as error:
        return str(error)


def _gap(client, place):
    return plain_gap_answer(place.settings, "case", "What then?", "show an error", client)


def _advise(client, place):
    return run_advisor(place.settings, sample_record(), place.rulebook, [], client)


def _reword(client, place):
    return new_wording(place.settings, dd_record("A hardcoded limit"), ITEM, client)


def _rules(client, place):
    return run_rule_check(place.settings, sample_record(), place.rulebook, client)


def _try_tagger(client, place):
    policy, folder = _built(place.folder, lambda: place.settings)
    return try_tagger(policy, place.settings, "m0.py", folder, client)


def _impact(client, place):
    index = StubIndex(["a.py"])
    return ai_check_rule(place.settings, RULE, {"a.py": "x\n"}, index, client=client)


def _safety(client, place):
    return check_request(place.settings, "text", client)


ASSUMED = {"assumptions": [{"text": "t", "given": "g", "when": "w", "then": "x"}]}
CRITERION = {"criterion": "Given a blank file, when it is read, then an error is shown"}

ONE_TRY = {
    "assumptions": (_assume, ASSUMED, lambda r: isinstance(r, list)),
    "gap answer": (_gap, CRITERION, lambda r: r[0] == "criterion"),
    "gap answer, not needed": (_gap, {"not_needed": True}, lambda r: r[0] == "not_needed"),
    "advisor": (_advise, {"advice": []}, lambda r: r.ran),
    "advice reword": (_reword, {"wording": "A new limit"}, lambda r: r == "A new limit"),
    "rule check": (_rules, {"conflicts": []}, lambda r: r.ran),
    "try the tagger": (_try_tagger, TAG, lambda r: r.result is not None),
    "rule impact": (_impact, {"breaks": "yes", "lines": [1]}, lambda r: bool(r["modules"])),
}
SAFETY = {"safety check": (_safety, {"verdict": "ok", "reason": "fine"}, lambda r: not r.ai_failed)}
CALLS = TWO_TRIES | ONE_TRY | SAFETY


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


@pytest.mark.parametrize("name", ONE_TRY)
def test_a_bad_reply_that_was_not_cut_is_still_asked_once(place, name):
    call, _, used = ONE_TRY[name]
    client = Cut(("no json", False))

    assert not used(call(client, place)) and len(client.prompts) == 1


def test_the_single_calls_with_a_message_say_that_the_reply_was_cut(place):
    assert _assume(Cut(_trap(ASSUMED), _trap(ASSUMED)), place).endswith(f"({TWICE})")
    assert _try_tagger(Cut(_trap(TAG), _trap(TAG)), place).message == TWICE
    stop = {"verdict": "stop", "reason": "sabotage"}
    assert _safety(Cut(_trap(stop), _trap(stop)), place).problem == TWICE


@pytest.mark.parametrize("first", [LLMClientError("down"), "no json"])
def test_the_safety_check_never_makes_more_than_two_calls(place, first):
    first = first if isinstance(first, Exception) else (first, False)
    ok = {"verdict": "ok", "reason": "fine"}
    client = Cut(first, _trap(ok), (json.dumps(ok), False))

    verdict = _safety(client, place)

    assert verdict.ai_failed and len(client.prompts) == 2
    assert verdict.problem == TWICE.replace(", twice", "")

    client = Cut(_trap(ok), LLMClientError("down"), (json.dumps(ok), False))
    assert _safety(client, place).problem == "down" and len(client.prompts) == 2


def test_a_bad_reply_after_a_cut_one_keeps_todays_message(place):
    """Only the last reply decides what is said."""
    good = stub_reply({"title": "Excel"})

    result = _interpret(Cut(_trap(good), ("no json", False)), place)

    assert not result.ok and result.message.startswith("I couldn't process that answer.")
