"""Fix G33 step 3 (R2, R5; T1, T2, T4, T7): the strict readers read a reply that thinks out loud.

Made-up content only. The reasoning has no tags, like the GLM replies seen at work on 21 Dec.
"""

import json
import logging
from datetime import UTC, datetime

import pytest

from agents.da_approach_agent import ApproachContext
from agents.da_approach_agent import parse_reply as approach_parse
from agents.da_approach_checks import PROPOSE
from agents.da_discover_agent import parse_reply as discover_parse
from agents.da_tester_agent import draft_test_case, write_test_plan
from agents.da_understand_agent import parse_reply as understand_parse
from agents.da_understand_assume import ask_assumptions
from pydantic_classes.da_approach_models import ApproachDecision
from pydantic_classes.da_request_record_models import RequestRecord
from tests.da_approach_samples import good_plan, good_test_plan, sample_discovery, sample_record
from tests.da_stub_client import StubClient, stub_reply

THINKING = (
    "The developer wants Excel uploads.\n"
    "I should keep the answer short.\n"
    "Nothing is unclear, so no questions.\n"
    "Now I write the JSON.\n\n"
)
NOT_JSON_NOTE = "The reply was not valid JSON. Reply with JSON only."
EXAMPLE = '{"colour": "blue"}'  # a made-up object that is the wrong shape for every reader
DECISIONS = [
    ApproachDecision(
        question="Where?", choice="Existing screen", custom=False,
        decided_at=datetime(2026, 10, 31, tzinfo=UTC),
    )
]
CASE = {"text": "t", "given": "g", "when": "w", "then": "x"}


def dumped(data) -> str:
    return json.dumps(data)


# Each reader: (name, the good JSON text, a function text -> (accepted, problems)).
def understand(text):
    record = RequestRecord(request_id="CVDA-2026-0001", rulebook_version=1)
    reply, problems = understand_parse(text, record, "")
    return reply is not None and problems == [], problems


def assumptions(text):
    from agents.da_understand_assume import AssumeError

    record = RequestRecord(request_id="CVDA-2026-0001", rulebook_version=1)
    try:
        ask_assumptions(StubClient(text), ["Q?"], record)
    except AssumeError as error:
        return False, [str(error)]
    return True, []


def discover(text):
    reply, problems = discover_parse(text, set(), "CVDA-2026-0001")
    return reply is not None and problems == [], problems


def approach(text, seed_rulebook=None):
    ctx = ApproachContext(
        charter=seed_rulebook.charter,
        record=sample_record(),
        discovery=sample_discovery(),
        policy=seed_rulebook.policy,
    )
    reply, problems = approach_parse(text, ctx, PROPOSE, set())
    return reply is not None and problems == [], problems


def via_tester_plan(text):
    result = write_test_plan(StubClient(text, text), sample_record(), DECISIONS, "")
    return result.ok, result.problems


def via_tester_case(text):
    result = draft_test_case(StubClient(text, text), sample_record(), DECISIONS, [], "blank", "")
    return result.ok, result.problems


GOOD_CASE = {"case": {"criterion_id": "AC-2", "given": "a blank workbook",
                      "expect": "the file is rejected as empty"}}
READERS = {
    "understand": (dumped(stub_reply({"title": "Add Excel uploads"})), understand),
    "assumptions": (dumped({"assumptions": [CASE]}), assumptions),
    "discover": (dumped({"findings": [], "limitations": ["One folder only."]}), discover),
    "tester_plan": (dumped(good_test_plan()), via_tester_plan),
    "tester_case": (dumped(GOOD_CASE), via_tester_case),
}


@pytest.fixture(params=sorted(READERS))
def reader(request):
    return READERS[request.param]


def test_t1_reasoning_then_json_is_accepted(reader):
    good, read = reader

    assert read(THINKING + good) == (True, [])


def test_t2_a_wrong_shape_example_before_or_after_the_real_reply_is_passed_over(reader):
    good, read = reader

    assert read(f"{THINKING}For instance {EXAMPLE}.\n{good}") == (True, [])
    assert read(f"{THINKING}{good}\nI could also write {EXAMPLE} but no.") == (True, [])


def test_t4_a_cut_off_reply_after_reasoning_fails_as_before(reader):
    good, read = reader
    accepted, problems = read(THINKING + good[: len(good) // 2])

    assert not accepted
    assert problems and all("wrong shape" not in p for p in problems)


def test_t1_t2_approach_reads_reasoning_then_the_plan(seed_rulebook):
    good = dumped(good_plan())

    assert approach(THINKING + good, seed_rulebook) == (True, [])
    assert approach(f"{THINKING}{good}\nOr {EXAMPLE} instead.", seed_rulebook) == (True, [])


def test_t4_approach_cut_off_reply_is_not_json(seed_rulebook):
    text = THINKING + dumped(good_plan())[:60]

    assert approach(text, seed_rulebook) == (False, [NOT_JSON_NOTE])


def test_a_wrong_reply_after_reasoning_still_gets_the_shape_message_of_the_last_object():
    record = RequestRecord(request_id="CVDA-2026-0001", rulebook_version=1)

    reply, problems = understand_parse(f"{THINKING}{EXAMPLE}", record, "")

    assert reply is None
    assert all(p.startswith("The reply has the wrong shape") for p in problems)


def test_t7_understand_logs_step_and_request_but_no_reply_text(caplog):
    record = RequestRecord(request_id="CVDA-2026-0042", rulebook_version=1)
    text = THINKING + dumped(stub_reply({"title": "Add Excel uploads"}))
    with caplog.at_level(logging.INFO):
        understand_parse(text, record, "")

    lines = [r.getMessage() for r in caplog.records if "other text" in r.getMessage()]
    assert len(lines) == 1
    assert lines[0].startswith("understand: request CVDA-2026-0042: read the JSON after ")
    assert "Excel uploads" not in lines[0] and "developer wants" not in caplog.text


def test_t7_approach_logs_its_step_name(caplog, seed_rulebook):
    with caplog.at_level(logging.INFO):
        approach(THINKING + dumped(good_plan()), seed_rulebook)

    assert any(
        r.getMessage().startswith(f"approach: request {sample_record().request_id}: read the JSON")
        for r in caplog.records
    )


def test_t7_tester_logs_its_step_names(caplog):
    with caplog.at_level(logging.INFO):
        via_tester_plan(THINKING + dumped(good_test_plan()))
        via_tester_case(THINKING + dumped(GOOD_CASE))

    text = caplog.text
    assert "tester plan: request" in text and "tester case: request" in text


def test_discover_reads_the_whole_reply_first_even_with_a_think_closing_tag_inside():
    good = dumped({"findings": [], "limitations": ["Never write </think> here."]})

    reply, problems = discover_parse(good, set())

    assert problems == [] and reply.limitations == ["Never write </think> here."]
