"""Fix G28 C3 (G28-2): "Go back to Understand" starts the criterion change. Built on the clash
world of test_da_g28_card (a record and approach made by hand)."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from agents import da_approach_flow as flow
from agents import da_criterion_change as change
from agents import da_refine_actions as actions
from agents import da_refine_lanes as lanes
from agents.da_approach_checks import compute_gate
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_approach import read_approach_state, save_approach_state
from db_table_functions.db_tbl_da_refine import read_refine_state, save_refine_state
from db_table_functions.db_tbl_da_understand import read_messages
from pydantic_classes.da_refine_models import RefineState
from tests.da_approach_play import at_review, discovery_confirmed_id, events_of
from tests.test_da_g28_card import _clash_world, _decision


@pytest.fixture
def asked(make_settings, published_rulebook, monkeypatch):
    settings = make_settings()
    request_id = discovery_confirmed_id(settings)
    at_review(settings, request_id)
    _clash_world(monkeypatch)
    view = flow.get_approach_view(settings, request_id)
    return settings, request_id, flow.ask_criterion_change(settings, request_id, view.revision)


def _chat(settings, request_id):
    with open_db(settings.db_path) as conn:
        return [m.text for m in read_messages(conn, request_id)]


def test_go_back_to_understand_opens_the_box_on_the_clashing_criterion(asked):
    settings, request_id, view = asked

    state = change.start_criterion_change(settings, request_id, view.revision)

    assert state.step == lanes.STEP_REQ_REVISE
    mark = state.criterion_change
    assert (mark.criterion_id, mark.decision_label, mark.from_status) == (
        "AC-2", "DD-2", "APPROACH_PROPOSED"
    )
    assert mark.prefill == (
        "Change AC-2 to: Given a short name, when it is checked, "
        "then print 'Username is too short.'."
    )
    status = flow.get_approach_view(settings, request_id).request.status
    assert status == "CLARIFICATION_IN_PROGRESS"
    assert (
        "Back in Understand to change AC-2. Decision DD-2 says "
        "Print INVALID USERNAME for all failures."
    ) in _chat(settings, request_id)
    [event] = events_of(settings, request_id, "criterion_change_started")
    assert event.details == {
        "criterion": "AC-2", "decision": "DD-2", "from_status": "APPROACH_PROPOSED"
    }


def test_the_refine_bar_shows_the_box_with_the_text_and_cancel_the_change(asked):
    settings, request_id, view = asked
    change.start_criterion_change(settings, request_id, view.revision)

    bar = actions.get_refine_bar(settings, request_id)

    assert bar.offered and bar.text_open
    assert bar.prefill.startswith("Change AC-2 to:")
    assert [label for _key, label in bar.buttons] == ["Cancel the change"]


def test_the_edit_runs_the_requirement_checkpoint_without_an_accepted_approach(asked):
    settings, request_id, view = asked
    state = change.start_criterion_change(settings, request_id, view.revision)

    after = lanes.revise(
        settings, request_id, state.revision,
        # the saved record (not the hand-made clash one) has AC-1 only
        correction="Change AC-1 to: Given a valid file, when it is uploaded, "
        "then print 'INVALID USERNAME'.",
    )

    assert after.step == lanes.STEP_REQ_CHECKPOINT
    assert after.pending_record.acceptance_criteria[0].then == "print 'INVALID USERNAME'"


def test_the_button_is_refused_when_not_at_the_confirm_step(asked):
    settings, request_id, view = asked
    change.start_criterion_change(settings, request_id, view.revision)

    with pytest.raises(flow.ApproachError, match="only possible before the first build"):
        change.start_criterion_change(settings, request_id, view.revision + 1)


def test_cancel_the_change_goes_back_to_the_same_approach_unchanged(asked):
    settings, request_id, view = asked
    state = change.start_criterion_change(settings, request_id, view.revision)
    before = flow.get_approach_view(settings, request_id)

    after = actions.perform_refine(settings, actions.CANCEL_CHANGE_KEY, request_id, state.revision)

    assert after.message == ""
    back = flow.get_approach_view(settings, request_id)
    assert back.request.status == "APPROACH_PROPOSED"
    assert back.request.version == before.request.version == 1
    assert back.step == "review"
    assert back.approach == before.approach
    assert "Change cancelled. Back to your approach." in [m.text for m in back.messages]
    assert len(events_of(settings, request_id, "criterion_change_cancelled")) == 1
    cleared = lanes.get_refine_state(settings, request_id)
    assert (cleared.step, cleared.criterion_change) == ("start", None)
    assert actions.get_refine_bar(settings, request_id).offered is False


def test_cancel_goes_back_to_ready_to_build_when_it_came_from_there(asked):
    settings, request_id, view = asked
    with open_db(settings.db_path) as conn:
        conn.execute("UPDATE da_requests SET status = 'READY_TO_BUILD'")
    state = change.start_criterion_change(settings, request_id, view.revision)

    change.cancel_criterion_change(settings, request_id, state.revision)

    assert flow.get_approach_view(settings, request_id).request.status == "READY_TO_BUILD"


def test_cancel_is_refused_when_no_change_is_open(asked):
    settings, request_id, _ = asked

    with pytest.raises(lanes.RefineError, match="no criterion change"):
        change.cancel_criterion_change(settings, request_id, 0)


EDIT = (
    "Change AC-1 to: Given a valid file, when it is uploaded, then print 'INVALID USERNAME'."
)


def _at_checkpoint(settings, request_id, view):
    state = change.start_criterion_change(settings, request_id, view.revision)
    return lanes.revise(settings, request_id, state.revision, correction=EDIT)


def _count_rounds(settings, request_id):
    with open_db(settings.db_path) as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM da_discovery_results WHERE request_id = ?", (request_id,)
        ).fetchone()[0]


def test_only_criteria_changed_keeps_the_discover_results_and_the_gate_accepts_them(asked):
    settings, request_id, view = asked
    checkpoint = _at_checkpoint(settings, request_id, view)
    rounds = _count_rounds(settings, request_id)

    outcome = actions.perform_refine(settings, "confirm_v2", request_id, checkpoint.revision)

    assert outcome.message == ""
    after = flow.get_approach_view(settings, request_id)
    # the skip goes on by itself to the new Approach (C5): no dead end on the screen
    assert (after.request.status, after.request.version) == ("APPROACH_PROPOSED", 2)
    assert _count_rounds(settings, request_id) == rounds
    [event] = events_of(settings, request_id, "discover_skipped")
    assert event.details == {"from_version": 1, "to_version": 2}
    assert change.SKIPPED_LINE in _chat(settings, request_id)
    discover_check = next(c for c in after.gate if c.name == "Discover done")
    assert discover_check.passed  # the round of v1 is kept, an audit row links it to v2
    # the same facts without the audit row: the kept round reads as built from an older version
    old = compute_gate(
        after.record, 2, after.approach, rounds, after.approach.discovery_round, None, None, 1
    )
    assert old[1].passed is False


def test_a_changed_summary_does_not_skip_discover(asked, monkeypatch):
    settings, request_id, view = asked
    checkpoint = _at_checkpoint(settings, request_id, view)
    real = change.flow.read_confirmed_record

    def record(conn, rid, version):
        found = real(conn, rid, version)
        return found.model_copy(update={"title": "An older title"}) if version == 1 else found

    monkeypatch.setattr(change.flow, "read_confirmed_record", record)
    confirmed = lanes.confirm_revision(settings, request_id, checkpoint.revision)
    assert confirmed.step == lanes.STEP_REQ_DISCOVER

    skipped = change.skip_discover_if_unchanged(settings, request_id, confirmed.revision)

    assert skipped is False
    assert flow.get_approach_view(settings, request_id).request.status == "CONFIRMED_FOR_DISCOVERY"
    assert events_of(settings, request_id, "discover_skipped") == []
    assert change.SEARCH_AGAIN_LINE in _chat(settings, request_id)


def test_only_the_criterion_change_file_passes_the_move_keyword():
    src = Path(__file__).resolve().parents[1] / "src"
    users = {
        path.name
        for path in src.rglob("*.py")
        if "criterion_change=True" in path.read_text(encoding="utf-8")
    }

    assert users == {"da_criterion_change.py"}


def test_the_new_approach_needs_a_new_accept_and_clears_the_marker(asked):
    """G28-5 (C5): after the skip, the Generator runs again, the accept is open again and the
    Refine marker is gone."""
    settings, request_id, view = asked
    with open_db(settings.db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        saved = read_approach_state(conn, request_id)
        saved.accepted_approach_version = 1
        saved.decisions = [
            _decision("Use a regex"), _decision("Print INVALID USERNAME for all failures")
        ]
        save_approach_state(conn, saved, saved.revision, datetime.now(UTC))
        conn.commit()
    view = flow.get_approach_view(settings, request_id)  # the save moved the revision
    checkpoint = _at_checkpoint(settings, request_id, view)
    actions.perform_refine(settings, "confirm_v2", request_id, checkpoint.revision)

    with open_db(settings.db_path) as conn:
        approach_state = read_approach_state(conn, request_id)
        after = read_refine_state(conn, request_id)
    assert approach_state.accepted_approach_version == 0
    assert [d.choice for d in approach_state.decisions] == ["Use a regex"]  # DD-2 asked again
    assert after.criterion_change is None
    assert after.step == "req_plan"
    assert flow.get_approach_view(settings, request_id).request.status == "APPROACH_PROPOSED"
    # nothing deleted: the old Approach is still saved as the older version (C5)
    with open_db(settings.db_path) as conn:
        versions = [row[0] for row in conn.execute(
            "SELECT approach_version FROM da_approach_versions WHERE request_id = ? ORDER BY 1",
            (request_id,),
        )]
    assert versions == [1, 2, 3]  # 1 and 2 from the setup, 3 is the new one


def test_the_bar_offers_confirm_v2_and_then_clears_with_no_build(asked):
    """Review must-fix 1: after Confirm v2 there is no build row; the screen must not go empty."""
    settings, request_id, view = asked
    checkpoint = _at_checkpoint(settings, request_id, view)
    bar = actions.get_refine_bar(settings, request_id)
    assert bar.offered and "confirm_v2" in [key for key, _ in bar.buttons]

    actions.perform_refine(settings, "confirm_v2", request_id, checkpoint.revision)

    assert flow.get_approach_view(settings, request_id).request.status == "APPROACH_PROPOSED"
    assert actions.get_refine_bar(settings, request_id).offered is False  # marker cleared


@pytest.mark.parametrize(
    ("step", "key"), [("req_findings", "findings_ok"), ("req_approach", "rev_approach")]
)
def test_the_later_lane_steps_show_their_button_with_no_build(asked, step, key):
    settings, request_id, view = asked
    change.start_criterion_change(settings, request_id, view.revision)
    with open_db(settings.db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        saved = read_refine_state(conn, request_id)
        saved.step = step
        save_refine_state(conn, saved, saved.revision, datetime.now(UTC))
        conn.commit()

    bar = actions.get_refine_bar(settings, request_id)

    assert bar.offered and key in [name for name, _ in bar.buttons]


def test_a_state_saved_before_g28_reads_none():
    old = RefineState.model_validate({"request_id": "CVDA-2026-0001"})

    assert old.criterion_change is None
