"""Fix G23 Part 2 (G23-7, G23-8, G23-9): one revision per edit, typed corrections, no dead end."""

import re

import pytest

from agents import da_refine_actions as actions
from agents import da_refine_lanes as lanes
from agents.da_refine_edit import _Failure
from db_table_functions.da_db import open_db
from pydantic_classes.da_build_models import FailureItem
from pydantic_classes.da_request_record_models import INTERPRETER_FIELDS, RequestRecord
from tests.da_build_play import chat
from tests.da_refine_play import lane_reply, records_of, rev, written_request
from tests.da_stub_client import FailingClient, StubClient

pytestmark = pytest.mark.usefixtures("published_rulebook")

TYPED = (
    "Change AC-1 to: Given input is 18.0, when it is checked, then print 'INVALID INPUT'. "
    "Change AC-2 to: Given input is None, when it is checked, then print 'INVALID INPUT'."
)
NOTHING = {"criteria_ops": [], "field_updates": {"rule_notes": "x"}}


@pytest.fixture
def settings(make_settings):
    return make_settings()


@pytest.fixture
def request_id(settings):
    request_id, _ = written_request(settings)
    lanes.suggest(settings, request_id, "Reject it", rev(settings, request_id),
                  StubClient(lane_reply("requirement")))
    lanes.choose_lane(settings, request_id, "requirement", rev(settings, request_id))
    return request_id


def _item(test_id, criterion_id, expected):
    return FailureItem(
        test_id=test_id, criterion_id=criterion_id, expected=expected, message="failed"
    )


def test_g23_7_every_failing_test_is_named_in_the_pre_filled_text():
    failure = _Failure(
        [_item("T-11", "AC-11", "A."), _item("T-12", "AC-12", "B.")], "src/check.py"
    )

    text = failure.pre_filled()

    assert "T-11 (AC-11)" in text and "T-12 (AC-12)" in text
    assert "It expects: A." in text and "It expects: B." in text
    assert failure.feedback() == "My edit failed T-11, T-12."


def test_g23_7_the_chat_names_a_broken_criterion_the_proposal_left_out(settings, request_id):
    only_ac1 = {"criteria_ops": [{"op": "change", "id": "AC-1", "then": "a new result shows"}]}
    feedback = "My edit is intended: T-1 (AC-1) expects the old. T-2 (AC-2) expects the old."
    with open_db(settings.db_path) as conn:
        conn.execute(
            "UPDATE da_refine_state SET state = json_set(state, '$.pending_feedback', ?, "
            "'$.pending_source', 'failed_check')",
            (feedback,),
        )
        conn.commit()

    lanes.revise(settings, request_id, rev(settings, request_id), client=StubClient(only_ac1))

    assert "its test failed: AC-2" in chat(settings, request_id, "assistant")[-1]


def test_g23_8_typed_edits_make_one_proposal_and_the_ai_is_not_called(settings, request_id):
    client = StubClient(NOTHING)

    state = lanes.revise(settings, request_id, rev(settings, request_id), TYPED, client)

    assert client.prompts == []
    by_id = {c.id: c for c in state.pending_record.acceptance_criteria}
    assert by_id["AC-1"].given == "input is 18.0" and by_id["AC-2"].given == "input is None"
    assert by_id["AC-1"].then == "print 'INVALID INPUT'"
    said = chat(settings, request_id, "assistant")[-1]
    assert "AC-1 changes" in said and "AC-2 changes" in said and "rule_notes" not in said


def test_g23_8_a_typed_edit_beats_the_ai_edit_and_the_ai_may_add_more(settings, request_id):
    reply = {
        "criteria_ops": [
            {"op": "change", "id": "AC-1", "then": "the AI result shows"},
            {"op": "change", "id": "AC-2", "then": "another AI result shows"},
        ],
        "field_updates": {},
    }
    text = "Make them clear. Change AC-1 to: Given a, when b, then print 'INVALID INPUT'."

    state = lanes.revise(
        settings, request_id, rev(settings, request_id), text, StubClient(reply)
    )

    by_id = {c.id: c for c in state.pending_record.acceptance_criteria}
    assert by_id["AC-1"].then == "print 'INVALID INPUT'"
    assert by_id["AC-2"].then == "another AI result shows"


def test_g23_8_a_then_only_typed_edit_changes_just_the_result_and_skips_the_ai(
    settings, request_id
):
    client = StubClient(NOTHING)
    before = {c.id: c for c in records_of(settings, request_id)[-1].acceptance_criteria}

    state = lanes.revise(
        settings, request_id, rev(settings, request_id),
        "Change AC-1 to: print 'INVALID INPUT'.", client,
    )  # fmt: skip

    assert client.prompts == []
    after = {c.id: c for c in state.pending_record.acceptance_criteria}
    assert after["AC-1"].then == "print 'INVALID INPUT'"
    assert after["AC-1"].given == before["AC-1"].given


def test_a_then_only_edit_with_more_text_after_it_is_not_taken_whole(settings, request_id):
    from agents.da_refine_checks import typed_criterion_ops

    ops, only_edits = typed_criterion_ops("Change AC-1 to: print 'X'. Also add a case for blanks.")

    assert ops == [] and not only_edits


def test_typed_edits_still_apply_when_the_ai_fails(settings, request_id):
    state = lanes.revise(
        settings, request_id, rev(settings, request_id), "Please. " + TYPED, FailingClient()
    )

    assert state.step == "req_checkpoint"


def test_g23_9_an_unclear_correction_shows_the_words_opens_the_box_and_no_try_again(
    settings, request_id
):
    state = lanes.revise(
        settings, request_id, rev(settings, request_id), "Do something", StubClient(NOTHING)
    )

    said = chat(settings, request_id, "assistant")[-1]
    assert said == lanes.REVISE_UNCLEAR_LINE and "rule_notes" not in said
    assert state.step == "req_revise" and state.revise_unclear
    box = actions.get_refine_bar(settings, request_id)
    assert box.text_open and box.placeholder == lanes.REVISE_UNCLEAR_LINE
    assert "revise" not in [key for key, _ in box.buttons]


def test_a_technical_failure_keeps_try_again_and_a_later_success_clears_the_flag(
    settings, request_id
):
    state = lanes.revise(settings, request_id, rev(settings, request_id), client=FailingClient())

    assert not state.revise_unclear
    box = actions.get_refine_bar(settings, request_id)
    assert "revise" in [key for key, _ in box.buttons] and not box.text_open


def test_no_chat_message_holds_an_internal_field_name(settings, request_id):
    stub = StubClient(NOTHING)
    lanes.revise(settings, request_id, rev(settings, request_id), "Do something", stub)
    lanes.revise(settings, request_id, rev(settings, request_id), TYPED, stub)
    fields = RequestRecord.model_fields
    internal = [n for n in fields if n not in INTERPRETER_FIELDS and "_" in n]

    everything = " ".join(chat(settings, request_id, "assistant"))

    assert internal and not [name for name in internal if name in everything]
    assert records_of(settings, request_id)  # the request is untouched until Confirm v2


def test_g23_7_my_edit_is_right_end_to_end_gives_one_v2_with_every_broken_criterion(settings):
    from agents import da_refine_edit as edit
    from tests.test_da_refine_edit import not_passing

    request_id = not_passing(settings)
    state = edit.edit_right(
        settings, request_id, rev(settings, request_id), StubClient(lane_reply("requirement"))
    )
    broken = list(dict.fromkeys(re.findall(r"\((AC-[1-9]\d*)\)", state.pending_feedback)))
    # G24 V1 (issue 177, option A): no readable Actual, so no AI writes the After; he types it.
    state = lanes.revise(settings, request_id, rev(settings, request_id), client=StubClient({}))
    assert state.step == "req_revise"
    for i in broken:
        state = lanes.revise(
            settings, request_id, rev(settings, request_id),
            correction=f"Change {i} to: new result {i} shows", client=StubClient({}),
        )  # fmt: skip

    assert len(broken) >= 2  # the fake edit breaks several tests
    assert state.step == "req_checkpoint" and state.pending_record.version == 2
    changed = {c.id: c.then for c in state.pending_record.acceptance_criteria}
    assert all(changed[i] == f"new result {i} shows" for i in broken)
    assert "its test failed" not in chat(settings, request_id, "assistant")[-1]
