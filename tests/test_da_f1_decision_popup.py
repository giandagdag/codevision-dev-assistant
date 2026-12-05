"""G12 Part F1: decisions join the question popup; one Understand AI call for all answers."""

from datetime import UTC, datetime

import pytest

from agents import da_understand_flow as flow
from agents.da_llm_client import LLMReply
from agents.da_question_popup import popup_questions
from agents.da_rule_conflicts import record_fingerprint
from agents.da_understand_answers import popup_next
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as page_callbacks
from db_table_functions.db_tbl_da_understand import get_session
from layouts.da_developer_assistant_page import render_workspace
from pydantic_classes.da_rule_conflict_models import Gap, RuleConflict
from tests import da_play

pytestmark = pytest.mark.usefixtures("published_rulebook")

GIVEN = "Given {}, when it runs, then it prints {}"
GAPS = [
    Gap("no arguments", "What with no arguments?", GIVEN.format("no arguments", "NONE")),
    Gap("empty file", "What about an empty file?", GIVEN.format("an empty file", "EMPTY")),
]


class CountingClient:
    """Tells the three kinds of call apart and counts the Understand ones (the interpreter)."""

    model = "fake"

    def __init__(self):
        self.understand_calls = self.rule_checks = 0

    def complete(self, prompt, system=None):
        if prompt.startswith("You are the design advisor"):
            text = '{"advice": []}'
        elif prompt.startswith("You are the rule check"):
            self.rule_checks += 1
            text = '{"conflicts": [], "uncovered": []}'
        else:
            self.understand_calls += 1
            text = '{"updates": {}, "ambiguities": [], "hint": ""}'
        return LLMReply(text=text, provider="fake", model="fake")


@pytest.fixture
def settings(make_settings):
    return make_settings()


def _decision_with_conflict_and_gaps(settings):
    """A request waiting on 1 decision that also holds 1 open conflict and 2 open gaps."""
    view = da_play.to_decision(settings)
    request_id = view.request.request_id
    session = get_session(settings.db_path, request_id)
    criterion = view.record.acceptance_criteria[0].id
    conflict = RuleConflict(criterion, "CV-PY-001", "Not plain", "it stores the file")
    with flow._turn(settings.db_path, request_id, session.revision, datetime.now(UTC)) as turn:
        turn.session.rule_conflicts, turn.session.gaps = [conflict], list(GAPS)
        turn.session.rule_check_state = "ok"
        turn.session.rule_check_for = record_fingerprint(turn.session.record)
    return flow.get_understand_view(settings, request_id)


def test_decision_conflict_and_gaps_are_four_questions_and_one_understand_call(settings):
    view = _decision_with_conflict_and_gaps(settings)
    request_id, client = view.request.request_id, CountingClient()
    questions = popup_questions(get_session(settings.db_path, request_id))
    assert sorted(q.kind for q in questions) == ["conflict", "decision", "gap", "gap"]
    assert view.open_questions == 4 and view.popup_open

    for question in questions:
        first = question.options[0]
        assert first.recommended  # the recommended answer is always listed first
        view = popup_next(settings, request_id, first.label, "", view.revision, client)
        if question is not questions[-1]:
            assert client.understand_calls == 0 and client.rule_checks == 0  # nothing between

    assert client.understand_calls == 1  # all the decision answers in one call
    assert client.rule_checks == 1
    said = [m.text for m in view.messages if m.text.startswith("Your answers:")]
    assert len(said) == 1 and "Decision" in said[0]
    assert view.record.decisions and view.open_questions == 0
    assert not get_session(settings.db_path, request_id).pending_decisions


def test_own_answer_for_a_decision_is_kept_as_the_choice(settings):
    view = da_play.to_decision(settings)
    request_id, client = view.request.request_id, CountingClient()
    (question,) = popup_questions(get_session(settings.db_path, request_id))
    assert question.options[-1].label == "My own answer"

    done = popup_next(
        settings, request_id, "My own answer", "Only sheets named Data", view.revision, client
    )

    assert done.record.decisions[-1].choice == "Only sheets named Data"
    assert client.understand_calls == 1


def test_a_session_waiting_on_a_decision_opens_with_the_popup_and_no_decision_buttons(settings):
    view = da_play.to_decision(settings)
    request_id = view.request.request_id
    assert view.choices  # the engine still knows its choices (old windows, tests)

    page = render_workspace(view)
    modal = page_callbacks._with_popup([], settings, view)

    assert len(modal) == 1 and modal[0].opened is True
    assert view.choices[0] not in str(page)  # the old decision buttons are not drawn
    assert "Question 1 of 1" in str(modal) and request_id
