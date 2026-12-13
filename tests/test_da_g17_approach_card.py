"""Fix G17 step 4 (spec A1 to A4): design choices as card questions; drafts make no AI call."""

import pytest

from agents import da_approach_flow as flow
from agents.da_approach_questions import approach_questions, card_answers, card_index
from agents.da_question_popup import APPROACH_PREFIX, HELP_CHOICE, OWN_ANSWER
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as page_cb
from callbacks.screen_callbacks.da_question_popup_callbacks import (
    box_for_option,
    perform_popup,
)
from db_table_functions.db_tbl_da_approach import ApproachError
from layouts.da_question_popup_layout import QUESTION_NEXT_ID, question_modal
from pydantic_classes.da_approach_models import ApproachState
from tests.da_approach_play import Tweaked, discovery_confirmed_id, proposed

pytestmark = pytest.mark.usefixtures("published_rulebook")

EXISTING = "Existing upload screen"
SECOND = {
    "question": "Which sheets are read?",
    "impact": "Decides whether hidden sheets are read.",
    "options": ["Visible sheets only", "All sheets"],
}


def two_choices(data):
    data["design_choices"].append(SECOND)


@pytest.fixture
def settings(make_settings):
    return make_settings()


@pytest.fixture
def request_id(settings):
    return discovery_confirmed_id(settings)


@pytest.fixture
def view(settings, request_id):
    return proposed(settings, request_id, two_choices)


def state_of(settings, request_id):
    return flow.get_card_state(settings, request_id)


def walk(component):
    yield component
    kids = getattr(component, "children", None)
    for kid in kids if isinstance(kids, (list, tuple)) else [kids]:
        if kid is not None and not isinstance(kid, (str, int, float)):
            yield from walk(kid)


def test_one_question_per_pending_choice_with_help_and_own_answer_last(settings, request_id, view):
    questions = approach_questions(state_of(settings, request_id))

    assert len(questions) == 2
    first = questions[0]
    assert first.key.startswith(APPROACH_PREFIX)
    labels = [o.label for o in first.options]
    assert labels[-2:] == [HELP_CHOICE, OWN_ANSWER]
    assert labels[:2] == ["Existing upload screen", "New upload screen"]
    assert not any(o.recommended for o in first.options)  # A3
    assert first.options[0].detail  # the full text sits under the label (A2)
    assert first.impact


def test_no_questions_outside_the_choices_step():
    assert approach_questions(None) == []
    assert approach_questions(ApproachState(request_id="CVDA-2026-0001")) == []


def test_the_card_draws_title_detail_and_waits_for_a_pick(settings, request_id, view):
    state = state_of(settings, request_id)
    card = question_modal(approach_questions(state), card_index(state), card_answers(state))

    parts = list(walk(card))
    radios = [p for p in parts if type(p).__name__ == "Radio"]
    assert "Question 1 of 2" in [getattr(p, "children", None) for p in parts]
    assert all(r.description for r in radios[:2])
    group = next(p for p in parts if type(p).__name__ == "RadioGroup")
    assert group.value is None  # nothing preselected
    assert any(getattr(p, "id", None) == QUESTION_NEXT_ID for p in parts)


def test_next_keeps_a_draft_makes_no_ai_call_and_moves_on(settings, request_id, view):
    first = approach_questions(state_of(settings, request_id))[0]

    flow.save_card_draft(settings, request_id, first.key, EXISTING, "", view.revision)

    after = state_of(settings, request_id)
    assert [d.option for d in after.draft_answers] == ["Existing upload screen"]
    assert after.draft_index == 1
    assert after.step == "choices" and len(after.pending_choices) == 2  # nothing was applied
    assert after.revision == view.revision + 1


def test_a_changed_answer_replaces_the_draft_and_back_goes_one_question(settings, request_id, view):
    first = approach_questions(state_of(settings, request_id))[0]
    flow.save_card_draft(settings, request_id, first.key, EXISTING, "", view.revision)
    revision = state_of(settings, request_id).revision
    flow.card_back(settings, request_id, revision)
    revision = state_of(settings, request_id).revision
    flow.save_card_draft(settings, request_id, first.key, "New upload screen", "", revision)

    after = state_of(settings, request_id)
    assert [d.option for d in after.draft_answers] == ["New upload screen"]
    assert list(card_answers(after)) == [first.key]


def test_an_own_answer_follows_the_custom_answer_rules(settings, request_id, view):
    first = approach_questions(state_of(settings, request_id))[0]

    with pytest.raises(ApproachError):
        flow.save_card_draft(settings, request_id, first.key, OWN_ANSWER, "  ", view.revision)
    with pytest.raises(ApproachError):
        flow.save_card_draft(settings, request_id, first.key, OWN_ANSWER, "x" * 301, view.revision)
    assert state_of(settings, request_id).draft_answers == []  # refused: nothing saved

    flow.save_card_draft(settings, request_id, first.key, OWN_ANSWER, " Use both ", view.revision)
    assert state_of(settings, request_id).draft_answers[0].text == "Use both"


def test_an_unknown_option_or_key_is_refused(settings, request_id, view):
    first = approach_questions(state_of(settings, request_id))[0]

    with pytest.raises(ApproachError):
        flow.save_card_draft(settings, request_id, first.key, "Not an option", "", view.revision)
    with pytest.raises(ApproachError):
        flow.save_card_draft(settings, request_id, "approach:gone", "x", "", view.revision)


def test_the_popup_callbacks_route_an_approach_key_to_drafts(settings, request_id, view):
    from dash.exceptions import PreventUpdate  # noqa: F401

    first = approach_questions(state_of(settings, request_id))[0]
    state = {"request_id": request_id, "revision": view.revision}

    refresh, message, error = perform_popup(
        settings, "da-question-next", "Existing upload screen", "", state, 3, first.key
    )
    assert (refresh, message, error) == (4, "", "")
    assert len(state_of(settings, request_id).draft_answers) == 1

    # the own-answer box label comes from the Approach question, not an Understand session
    label, style = box_for_option(settings, state, OWN_ANSWER, first.key)
    assert label == "Your own answer" and style == {}
    _, style = box_for_option(settings, state, "Existing upload screen", first.key)
    assert style == {"display": "none"}


def test_a_stale_window_gets_the_stale_sentence_in_the_card(settings, request_id, view):
    first = approach_questions(state_of(settings, request_id))[0]
    state = {"request_id": request_id, "revision": view.revision - 1}

    refresh, _, error = perform_popup(
        settings, "da-question-next", "Existing upload screen", "", state, 3, first.key
    )
    assert error and state_of(settings, request_id).draft_answers == []


def test_drafts_survive_a_redraw_and_the_old_buttons_still_work(settings, request_id, view):
    first = approach_questions(state_of(settings, request_id))[0]
    flow.save_card_draft(settings, request_id, first.key, EXISTING, "", view.revision)

    again = flow.get_approach_view(settings, request_id)  # the page reads this on every redraw
    assert again.step == "choices" and again.buttons  # step 4 keeps the buttons (plan F4)
    # a draft does not change the one-settle-call rule: drafts are not decisions
    settle = Tweaked("settle")
    again = flow.choose_design_option(
        settings, request_id, "Existing upload screen", again.revision, generator=settle
    )
    assert settle.prompts == [] and again.step == "choices"


def test_the_card_is_not_drawn_until_step_5_switches_it_on(settings, request_id, view, monkeypatch):
    page = ["page"]

    assert page_cb.CARD_AT_CHOICES is False
    assert page_cb._with_approach_card(page, settings, request_id, view) is page

    monkeypatch.setattr(page_cb, "CARD_AT_CHOICES", True)
    approach_cut = view.model_copy(update={"step": "review"})
    assert page_cb._with_approach_card(page, settings, request_id, approach_cut) is page


def test_an_old_row_without_drafts_loads_empty(settings, request_id, view):
    state = state_of(settings, request_id)

    assert state.draft_answers == [] and state.draft_index == 0
    assert ApproachState.model_validate({"request_id": request_id}).draft_answers == []
