"""Fix G24 V2 and V3 (G24-3, G24-5): a note is not a question; only the changed parts are asked."""

import json

import pytest

from agents import da_refine_lanes as lanes
from agents.da_llm_client import LLMReply
from agents.da_rule_conflicts import gap_answered_by_criterion, keep_real_gaps
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_refine import read_all_records
from pydantic_classes.da_request_record_models import AcceptanceCriterion
from pydantic_classes.da_rule_conflict_models import Gap
from tests.da_refine_play import lane_reply, rev, written_request
from tests.da_stub_client import StubClient
from tests.test_da_refine_lanes import CHANGE_AND_ADD

pytestmark = pytest.mark.usefixtures("published_rulebook")


class CheckClient:
    """The rule check answers with the conflicts and gaps given."""

    model = "fake"

    def __init__(self, conflicts=(), gaps=()):
        self.reply = {"conflicts": list(conflicts), "uncovered": list(gaps)}

    def complete(self, prompt, system=None):
        return LLMReply(text=json.dumps(self.reply), provider="fake", model="fake")


def _conflict(criterion, rule):
    return {"criterion": criterion, "rule": rule, "why": "Not plain", "fix": "x"}


@pytest.fixture
def settings(make_settings):
    return make_settings()


@pytest.fixture
def request_id(settings):
    request_id, _ = written_request(settings)
    lanes.suggest(
        settings, request_id, "Reject big files", rev(settings, request_id),
        StubClient(lane_reply("requirement")),
    )  # fmt: skip
    lanes.choose_lane(settings, request_id, "requirement", rev(settings, request_id))
    lanes.revise(settings, request_id, rev(settings, request_id), client=StubClient(CHANGE_AND_ADD))
    return request_id


def _pending(settings, request_id):
    return lanes.get_refine_state(settings, request_id).pending_record


def test_g24_3_an_fyi_or_should_fix_conflict_is_a_note_and_does_not_block(settings, request_id):
    other = {**_conflict("AC-2", "CV-PY-005"), "fix": "another wording"}  # same fix would merge
    client = CheckClient([_conflict("AC-2", "CV-PY-001"), other])

    found = lanes.check_record(settings, request_id, _pending(settings, request_id), client)

    assert found["check_conflicts"] == [] and lanes.check_lines(found) == []
    notes = found["pending_record"].rule_notes
    assert len(notes) == 2 and all(n.startswith("AC-2:") for n in notes)


def test_g24_3_confirm_goes_through_and_v2_holds_the_notes_once(settings, request_id):
    client = CheckClient([_conflict("AC-2", "CV-PY-001")])
    lanes.check_record(settings, request_id, _pending(settings, request_id), client)

    lanes.confirm_revision(settings, request_id, rev(settings, request_id), client=client)

    with open_db(settings.db_path) as conn:
        newest = read_all_records(conn, request_id)[-1]
    assert newest.version == 2
    assert len([n for n in newest.rule_notes if n.startswith("AC-2:")]) == 1


def test_g24_3_a_must_fix_conflict_on_a_changed_criterion_still_blocks(settings, request_id):
    client = CheckClient([_conflict("AC-2", "CV-PY-003")])

    pending = _pending(settings, request_id)
    found = lanes.check_record(settings, request_id, pending, client)

    ids = [c.id for c in pending.acceptance_criteria]
    assert [c.rule for c in found["check_conflicts"]] == ["CV-PY-003"], ids


def test_g24_4_a_conflict_on_a_criterion_the_edit_did_not_touch_is_not_asked(
    settings, request_id
):
    client = CheckClient([_conflict("AC-1", "CV-PY-003")])  # the edit changed AC-2 and added AC-2

    found = lanes.check_record(settings, request_id, _pending(settings, request_id), client)

    assert found["check_conflicts"] == []


def test_g24_4_a_gap_unrelated_to_the_changed_criteria_is_not_asked(settings, request_id):
    gap = {"case": "no arguments", "question": "What then?", "suggested_criterion": "g"}

    found = lanes.check_record(settings, request_id, _pending(settings, request_id),
                               CheckClient(gaps=[gap]))  # fmt: skip

    assert found["check_gaps"] == []


def _record_with(settings, request_id, given, when, then):
    record = _pending(settings, request_id)
    item = AcceptanceCriterion(id="AC-9", kind="failure", given=given, when=when, then=then)
    return record.model_copy(update={"acceptance_criteria": [*record.acceptance_criteria, item]})


def test_g24_5_a_number_gap_that_a_criterion_already_answers_is_dropped(settings, request_id):
    record = _record_with(
        settings, request_id, "the input is 18.5", "it is checked", "it is rejected"
    )
    gap = Gap("is 18.5 rejected?", "What happens with 18.5?", "")

    assert gap_answered_by_criterion(gap, record)
    assert not gap_answered_by_criterion(Gap("is 19 rejected?", "What happens?", ""), record)
    assert not gap_answered_by_criterion(Gap("no number here", "What then?", ""), record)


def test_g24_5_the_understand_path_drops_the_same_gap(settings, request_id, published_rulebook):
    record = _record_with(
        settings, request_id, "the input is 18.5", "it is checked", "it is rejected"
    )
    gap = Gap("is 18.5 rejected?", "What happens with 18.5?", "")

    assert keep_real_gaps([gap], record, published_rulebook.rulebook) == []
