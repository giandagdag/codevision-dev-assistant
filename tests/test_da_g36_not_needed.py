"""Fix G36 Part E: "Not needed" always works, also with a full out-of-scope list (T10, G36-5)."""

from datetime import UTC, datetime

import pytest

from agents import da_refine_lanes as lanes
from agents import da_understand_flow as flow
from agents.da_approach_checks import decision_conflicts
from agents.da_question_popup import NOT_NEEDED, OWN_ANSWER
from agents.da_refine_questions import answer_revision_question, revision_questions
from agents.da_rule_conflicts import (
    keep_real_gaps,
    plain_conflicts,
    record_fingerprint,
    texts_of,
)
from agents.da_understand_rules import NOT_NEEDED_PREFIX
from db_table_functions.da_db import begin_write, open_db
from db_table_functions.db_tbl_da_refine import save_refine_state
from pydantic_classes.da_request_record_models import Decision, RequestRecord
from pydantic_classes.da_rule_conflict_models import Gap
from tests.da_full_list import make_gap, press_next, request_with, session_of
from tests.da_refine_play import rev
from tests.test_da_rule_check_versions import RuleClient, _at_v2_checkpoint
from tests.test_da_understand_answers import GapsClient

pytestmark = pytest.mark.usefixtures("published_rulebook")
REASON = "Login, passwords, and access control stay with another team, the limit is unknown"
NOW = datetime(2026, 12, 23, 9, 0, tzinfo=UTC)


@pytest.fixture
def settings(make_settings):
    return make_settings()


def _saved_decision(record: RequestRecord, reason: str = REASON) -> Decision:
    """The one "Not needed" decision; the full out-of-scope list is unchanged."""
    assert len(record.out_of_scope) == 20
    assert not any("Not needed" in line for line in record.out_of_scope)
    RequestRecord.model_validate(record.model_dump())  # it loads again
    (found,) = [d for d in record.decisions if d.choice.startswith("Not needed: ")]
    assert found.choice == f"Not needed: {reason}"[:300]
    return found


def _asked_again(record: RequestRecord, gap: Gap, rulebook) -> bool:
    return keep_real_gaps([gap], record, rulebook) != []


@pytest.mark.parametrize("reason", [REASON, "a long reason " * 40])
def test_t10_the_question_card_saves_a_decision(settings, seed_rulebook, reason):
    request_id = request_with(settings, 5, gaps=1, not_wanted=20)
    gap = make_gap(0)

    client = GapsClient()
    view = press_next(settings, request_id, NOT_NEEDED, reason.strip(), client=client)

    found = _saved_decision(view.record, reason.strip())
    assert gap.case in found.question and gap.question in found.question
    assert not _asked_again(view.record, gap, seed_rulebook)
    # his reason names an out-of-scope item and the word "limit": neither blocks Confirm
    assert view.open_questions == 0 and view.request.status == "READY_FOR_CONFIRMATION"
    assert "decisions" in view.changed_fields
    said = [m.text for m in view.messages if m.text.startswith("Your answers:")][0]
    assert f"Gap 1: {gap.case} → Not needed: {reason.strip()}" in said


def test_t10_an_own_answer_that_is_kept_as_a_reason_saves_a_decision_too(settings):
    request_id = request_with(settings, 5, gaps=1, not_wanted=20)

    # GapsClient does not know the wording question, so the answer is kept as a reason
    view = press_next(settings, request_id, OWN_ANSWER, REASON, client=GapsClient())

    _saved_decision(view.record)


def test_t10_the_older_button_path_saves_a_decision_and_keeps_the_other_gap(
    settings, seed_rulebook
):
    request_id = request_with(settings, 5, gaps=2, not_wanted=20)
    revision = session_of(settings, request_id).revision

    view = flow.gap_not_needed(settings, request_id, f"{NOT_NEEDED_PREFIX}1", REASON, revision)

    _saved_decision(view.record)
    assert view.changed_fields == ["decisions"]
    assert view.open_questions == 1  # the check still counts: the second gap is not lost
    assert not _asked_again(view.record, make_gap(0), seed_rulebook)
    assert _asked_again(view.record, make_gap(1), seed_rulebook)


def test_t10_refine_saves_a_decision(settings, seed_rulebook):
    request_id = _at_v2_checkpoint(settings)
    gap = make_gap(0)
    state = lanes.get_refine_state(settings, request_id)
    full = state.pending_record.model_copy(
        update={"out_of_scope": [f"Excluded thing {n}" for n in range(20)]}
    )
    changed = state.model_copy(update={"pending_record": full, "check_gaps": [gap]})
    with open_db(settings.db_path) as conn:
        begin_write(conn)
        save_refine_state(conn, changed, state.revision, NOW)
    key = revision_questions(lanes.get_refine_state(settings, request_id))[0].key

    answer_revision_question(
        settings, request_id, rev(settings, request_id), key, NOT_NEEDED, REASON,
        RuleClient(conflict=False),
    )  # fmt: skip

    after = lanes.get_refine_state(settings, request_id)
    _saved_decision(after.pending_record)
    assert after.check_gaps == [] and after.check_conflicts == []
    assert not _asked_again(after.pending_record, gap, seed_rulebook)


def test_with_room_it_is_still_an_out_of_scope_line(settings):
    request_id = request_with(settings, 5, gaps=1, not_wanted=19)

    view = press_next(settings, request_id, NOT_NEEDED, REASON, client=GapsClient())

    assert view.record.out_of_scope[-1] == f"Not needed: {make_gap(0).case}: {REASON}"
    assert not any(d.choice.startswith("Not needed") for d in view.record.decisions)


def _record(*decisions: tuple[str, str], **changes) -> RequestRecord:
    made = [Decision(question=q, choice=c, decided_at=NOW) for q, c in decisions]
    return RequestRecord(
        request_id="CVDA-2026-0001", rulebook_version=1, decisions=made, **changes
    )


def test_the_check_reads_the_same_text_with_and_without_the_decision(seed_rulebook):
    gap_line = ("Gap: apple parcel: What then?", f"Not needed: {REASON}")
    plain, more = _record(("Which colour?", "Blue")), _record(gap_line, ("Which colour?", "Blue"))

    assert "DD-1" not in texts_of(more)
    assert texts_of(more)["DD-2"] == texts_of(plain)["DD-1"]  # the numbers do not move
    assert record_fingerprint(_record(gap_line)) == record_fingerprint(_record())
    assert plain_conflicts(more, seed_rulebook) == []


def test_typed_not_needed_on_a_normal_decision_is_still_checked(seed_rulebook):
    typed = _record(("Who may open the page?", f"Not needed: {REASON}"))

    assert "DD-1" in texts_of(typed)
    assert [c.criterion for c in plain_conflicts(typed, seed_rulebook)] == ["DD-1"]


def test_a_reworded_big_number_gap_stays_answered(seed_rulebook):
    answered = _record(("Gap: age over 150: What then?", "Not needed: ages are checked before"))
    gap = Gap("very large age", "What with a very large age?", "")

    assert not _asked_again(answered, gap, seed_rulebook)


def test_the_approach_clash_check_leaves_the_decision_out():
    from tests.test_da_g23_approach_decisions import _approach
    from tests.test_da_g23_approach_decisions import _record as failure_record

    text = "Not needed: we print 'NOPE' for all failures"
    gap = Decision(question="Gap: apple parcel: What then?", choice=text, decided_at=NOW)
    normal = Decision(question="What about errors?", choice=text, decided_at=NOW)

    assert decision_conflicts(failure_record(decisions=[normal]), _approach()) != []
    assert decision_conflicts(failure_record(decisions=[gap]), _approach()) == []
