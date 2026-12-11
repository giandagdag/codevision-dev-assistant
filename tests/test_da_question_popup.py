"""G12 Q1/Q2/Q6 (step 14a): the question list, the options per kind, the answers on the session."""

import pytest

from agents import da_question_popup as qp
from agents.da_purpose import PURPOSE_QUESTION
from agents.da_rule_check_agent import run_rule_check
from agents.da_rule_conflicts import record_fingerprint
from agents.da_understand_flow import get_understand_view
from callbacks.screen_callbacks.da_developer_assistant_page_callbacks import _with_popup
from db_table_functions.db_tbl_da_understand import get_session
from pydantic_classes.da_request_record_models import (
    PendingDecision,
    RequestRecord,
    UnderstandSession,
)
from pydantic_classes.da_rule_conflict_models import Gap, RuleConflict
from tests.da_old_shapes import old_button_session_request

RID = "CVDA-2026-0001"
CONFLICT = RuleConflict("SUMMARY", "R1", "It breaks R1.", "Use a safer wording.")
GAP = Gap("no arguments", "What should happen?", "Given none, when it runs, then it returns 0")


def make_session(**changes) -> UnderstandSession:
    record = RequestRecord(request_id=RID, rulebook_version=1)
    session = UnderstandSession(request_id=RID, record=record, rule_check_state="ok")
    session.rule_check_for = record_fingerprint(record)
    for name, value in changes.items():
        setattr(session, name, value)
    return session


def test_questions_run_conflicts_then_gaps_then_decisions():
    decision = PendingDecision(question="Which store?", options=["File", "Table"])
    session = make_session(rule_conflicts=[CONFLICT], gaps=[GAP], pending_decisions=[decision])

    assert [q.kind for q in qp.open_questions(session)] == ["conflict", "gap", "decision"]


def test_options_per_kind_recommended_first_own_answer_last():
    decision = PendingDecision(question="Which store?", options=["File", "Table"])
    session = make_session(rule_conflicts=[CONFLICT], gaps=[GAP], pending_decisions=[decision])
    conflict, gap, pick = qp.open_questions(session)

    # G13 Q4: "I need help" is the last option on every question
    assert [o.shown for o in conflict.options] == [
        "Use the suggested wording (Recommended)", "Ask a senior for an exception",
        "My own answer", "I need help",
    ]  # fmt: skip
    assert [o.shown for o in gap.options] == [
        "Add the suggested criterion (Recommended)", "Not needed", "My own answer", "I need help"
    ]
    assert [o.shown for o in pick.options] == [
        "File (Recommended)", "Table", "My own answer", "I need help"
    ]


def test_no_suggestion_means_no_recommended_option():
    bare = RuleConflict("SUMMARY", "R1", "Advice only.", "")
    (question,) = qp.open_questions(make_session(rule_conflicts=[bare]))

    assert not any(o.recommended for o in question.options)


def test_purpose_question_recommends_from_the_request_text():
    record = RequestRecord(
        request_id=RID, rulebook_version=1, objective="Write a file another program loads"
    )
    choices = ["A person reads it", "Another program"]
    decision = PendingDecision(question=PURPOSE_QUESTION, options=choices)
    session = make_session(record=record, pending_decisions=[decision])
    (question,) = qp.open_questions(session)

    assert question.options[0].shown == "Another program (Recommended)"


def test_reason_options_need_ten_characters_and_own_answer_needs_text():
    session = make_session(rule_conflicts=[CONFLICT])
    (question,) = qp.open_questions(session)

    assert qp.answer_problem(question, qp.ASK_SENIOR, "too short") == qp.REASON_TOO_SHORT
    assert qp.answer_problem(question, qp.ASK_SENIOR, "a real reason here") == ""
    assert qp.answer_problem(question, qp.OWN_ANSWER, "  ") == qp.OWN_ANSWER_EMPTY
    assert qp.answer_problem(question, "Something else", "") == qp.NO_OPTION


def test_one_answer_per_question_and_a_new_answer_replaces_it():
    session = make_session(rule_conflicts=[CONFLICT], gaps=[GAP])
    conflict, gap = qp.open_questions(session)

    assert qp.save_answer(session, conflict, qp.USE_WORDING, "") == ""
    assert qp.save_answer(session, conflict, qp.OWN_ANSWER, "my words") == ""
    assert [a.option for a in session.question_answers] == [qp.OWN_ANSWER]
    assert qp.unanswered(session) == [gap]


def test_a_refused_answer_changes_nothing():
    session = make_session(gaps=[GAP])
    (gap,) = qp.open_questions(session)

    assert qp.save_answer(session, gap, qp.NOT_NEEDED, "short") == qp.REASON_TOO_SHORT
    assert session.question_answers == []
    assert session.answered_gaps == []


def test_an_answered_gap_is_remembered_and_a_reworded_gap_is_dropped(
    make_settings, published_rulebook
):
    session = make_session(gaps=[GAP])
    (gap,) = qp.open_questions(session)
    qp.save_answer(session, gap, qp.ADD_CRITERION, "")
    assert session.answered_gaps == ["no arguments"]

    class _Reply:  # the fake AI finds the same gap again, in new words
        text = (
            '{"conflicts": [], "uncovered": [{"case": "no arguments given", "question": "q",'
            ' "suggested_criterion": "Given zero args, when run, then 1"}]}'
        )
        provider, model = "fake", "fake"

    class _Client:
        def complete(self, prompt):
            return _Reply()

    settings = make_settings()
    again = run_rule_check(
        settings, session.record, published_rulebook.rulebook, _Client(),
        tuple(session.answered_gaps),
    )  # fmt: skip
    assert again.ran and again.gaps == []


def test_old_button_style_session_reads_and_shows_its_gap(make_settings, published_rulebook):
    settings = make_settings()
    request_id = old_button_session_request(settings)
    session = get_session(settings.db_path, request_id)

    assert session.question_answers == [] and session.answered_gaps == []
    assert session.popup_index == 0
    assert [q.kind for q in qp.open_questions(session)] == ["gap"]
    view = get_understand_view(settings, request_id)  # the real screen path: the popup shows
    assert view.open_questions == 1 and view.popup_open
    page = _with_popup([], settings, view)
    assert len(page) == 1 and "display" not in page[0].style  # G16 C1/C7: shown = no display none


@pytest.mark.parametrize("kind", ["conflict", "gap"])
def test_question_keys_stay_the_same_after_a_recheck(kind):
    session = make_session(rule_conflicts=[CONFLICT], gaps=[GAP])
    first = [q.key for q in qp.open_questions(session) if q.kind == kind]
    second = [q.key for q in qp.open_questions(session) if q.kind == kind]

    assert first == second
