"""G12 Part F1: decisions join the question popup; one Understand AI call for all answers."""

from datetime import UTC, datetime

import pytest

from agents import da_understand_flow as flow
from agents.da_llm_client import LLMReply
from agents.da_purpose import PURPOSE_CHOICES, PURPOSE_QUESTION
from agents.da_question_popup import popup_questions
from agents.da_rule_conflicts import record_fingerprint
from agents.da_understand_answers import popup_next
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as page_callbacks
from db_table_functions.db_tbl_da_understand import get_session
from layouts.da_developer_assistant_page import render_workspace
from pydantic_classes.da_request_record_models import PendingDecision
from pydantic_classes.da_rule_conflict_models import Gap, RuleConflict
from tests import da_play
from tests.da_old_shapes import DECISION_OPTIONS, DECISION_QUESTION, old_decision_session_request
from tests.da_tree import components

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
        self.understand_prompts = []

    def complete(self, prompt, system=None):
        if prompt.startswith("You are the design advisor"):
            text = '{"advice": []}'
        elif prompt.startswith("You are the rule check"):
            self.rule_checks += 1
            text = '{"conflicts": [], "uncovered": []}'
        else:
            self.understand_calls += 1
            self.understand_prompts.append(prompt)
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
    # CV-PY-003 is a Must fix rule, so the conflict blocks (a Should fix one is only a note)
    conflict = RuleConflict(criterion, "CV-PY-003", "Not plain", "it stores the file")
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

    for number, question in enumerate(questions, 1):
        first = question.options[0]
        assert first.recommended  # the recommended answer is always listed first
        shown = str(page_callbacks._with_popup([], settings, view))
        assert f"Question {number} of 4" in shown  # one question at a time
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
    assert question.options[-2].label == "My own answer"  # "I need help" is last (spec Q4)

    done = popup_next(
        settings, request_id, "My own answer", "Only sheets named Data", view.revision, client
    )

    assert done.record.decisions[-1].choice == "Only sheets named Data"
    assert client.understand_calls == 1


def is_choice(button) -> bool:
    return isinstance(getattr(button, "id", None), dict)


def test_a_box_left_filled_under_a_listed_option_is_not_what_the_ai_reads(settings):
    view = da_play.to_decision(settings)
    request_id, client = view.request.request_id, CountingClient()
    (question,) = popup_questions(get_session(settings.db_path, request_id))
    first = question.options[0].label
    stale = "text typed then abandoned"

    done = popup_next(settings, request_id, first, stale, view.revision, client)

    assert done.record.decisions[-1].choice == first
    assert stale not in client.understand_prompts[0]


def test_the_purpose_question_is_answered_in_the_popup(settings):
    view = da_play.to_decision(settings)
    request_id, client = view.request.request_id, CountingClient()
    with flow._turn(settings.db_path, request_id, view.revision, datetime.now(UTC)) as turn:
        turn.session.pending_decisions = [
            PendingDecision(question=PURPOSE_QUESTION, options=list(PURPOSE_CHOICES))
        ]
    view = flow.get_understand_view(settings, request_id)
    (question,) = popup_questions(get_session(settings.db_path, request_id))
    # no own answer here; "I need help" is added last on every question (spec Q4)
    assert [o.label for o in question.options][:-1] == list(PURPOSE_CHOICES)
    chosen = question.options[-2].label

    done = popup_next(settings, request_id, chosen, "", view.revision, client)

    assert done.record.output_consumer == PURPOSE_CHOICES[chosen]
    assert not get_session(settings.db_path, request_id).pending_decisions


def test_a_session_waiting_on_a_decision_opens_with_the_popup_and_only_help_as_a_button(settings):
    view = da_play.to_decision(settings)
    assert view.choices  # the engine still knows its choices (old windows, tests)

    page = render_workspace(view)
    modal = page_callbacks._with_popup([], settings, view)

    assert len(modal) == 1 and "display" not in modal[0].style  # G16 C1/C7
    assert [b.children for b in components(page, "Button") if is_choice(b)] == [flow.HELP_OPTION]
    assert "Question 1 of 1" in str(modal)


def test_an_old_session_saved_on_a_decision_opens_with_the_popup(settings):
    """F-2: a session saved before the popup existed (no G12 fields), written by plain SQL."""
    request_id = old_decision_session_request(settings)
    view = flow.get_understand_view(settings, request_id)

    assert view.open_questions == 1 and view.popup_open
    page = render_workspace(view)
    modal = page_callbacks._with_popup([], settings, view)
    assert "display" not in modal[0].style and DECISION_QUESTION in str(modal)  # G16 C1/C7
    assert "Visible worksheets only (Recommended)" in str(modal)
    assert [b.children for b in components(page, "Button") if is_choice(b)] == [flow.HELP_OPTION]
    answer = DECISION_OPTIONS[0]
    done = popup_next(settings, request_id, answer, "", view.revision, CountingClient())
    assert done.record.decisions[-1].choice == answer and done.open_questions == 0
