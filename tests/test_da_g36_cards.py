"""Fix G36 Part B: the right message on the right card (T4, T5, T6 first half)."""

import json

import pytest

from agents.da_question_popup import ADD_CRITERION, NOT_NEEDED, OWN_ANSWER
from agents.da_understand_answers import popup_back
from agents.da_understand_rules import FULL_LIST_MESSAGE, NO_CRITERION_MESSAGE
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as page_callbacks
from db_table_functions.db_tbl_da_understand import UnderstandError
from pydantic_classes.da_request_record_models import LIST_LENGTH_LIMIT, QuestionAnswer
from pydantic_classes.da_rule_conflict_models import Gap
from tests.da_full_list import make_gap, press_next, request_with, session_of
from tests.test_da_g13_own_gap import PlainClient

pytestmark = pytest.mark.usefixtures("published_rulebook")
REASON = "this parcel is never sent"


@pytest.fixture
def settings(make_settings):
    return make_settings()


def _refused(settings, request_id, message, option, text=""):
    before = session_of(settings, request_id)
    with pytest.raises(UnderstandError) as error:
        press_next(settings, request_id, option, text)
    assert str(error.value) == message
    assert session_of(settings, request_id) == before  # nothing is saved


def test_t4_the_full_list_message_names_the_real_reason():
    assert f"({LIST_LENGTH_LIMIT} of {LIST_LENGTH_LIMIT})" in FULL_LIST_MESSAGE
    assert FULL_LIST_MESSAGE != NO_CRITERION_MESSAGE


def test_t4_a_full_list_is_said_on_the_first_card_not_the_last(settings):
    request_id = request_with(settings, 20, gaps=2)

    _refused(settings, request_id, FULL_LIST_MESSAGE, ADD_CRITERION)


def test_t4_bad_text_is_said_on_its_own_card(settings):
    gap = Gap("apple parcel", "What then?", "It prints APPLE")
    request_id = request_with(settings, 5, gaps=[gap, make_gap(1)])

    _refused(settings, request_id, NO_CRITERION_MESSAGE, ADD_CRITERION)


@pytest.mark.parametrize("then", ["x" * 301, ","])
def test_t4_a_part_that_does_not_fit_is_plain_words_not_a_raw_error(settings, then):
    request_id = request_with(settings, 5, gaps=2)

    text = f"Given a parcel, when it is sent, then {then}"
    _refused(settings, request_id, NO_CRITERION_MESSAGE, OWN_ANSWER, text)


def test_t5_back_change_an_answer_and_the_card_that_no_longer_fits_says_so(settings):
    request_id = request_with(settings, 19, gaps=3)
    press_next(settings, request_id, NOT_NEEDED, REASON)
    press_next(settings, request_id, ADD_CRITERION)
    for _ in range(2):
        popup_back(settings, request_id, session_of(settings, request_id).revision)

    press_next(settings, request_id, ADD_CRITERION)  # takes the last place

    assert session_of(settings, request_id).popup_index == 1
    _refused(settings, request_id, FULL_LIST_MESSAGE, ADD_CRITERION)


def test_t5_finish_opens_the_earlier_card_that_no_longer_fits(settings):
    # as saved by a version that tested the answers only at the end
    answers = [
        QuestionAnswer(key="gap:apple parcel", option=ADD_CRITERION),
        QuestionAnswer(key="gap:bridge parcel", option=ADD_CRITERION),
    ]
    request_id = request_with(settings, 19, gaps=3, answers=answers, popup_index=2)

    view = press_next(settings, request_id, NOT_NEEDED, REASON)  # Finish on card 3

    session = session_of(settings, request_id)
    assert session.popup_index == 1 and session.popup_error == FULL_LIST_MESSAGE
    assert len(session.question_answers) == 3  # the last answer is kept
    assert len(session.record.acceptance_criteria) == 19 and view.open_questions == 3
    page = str(page_callbacks._with_popup([], settings, view))
    assert "Question 2 of 3" in page and FULL_LIST_MESSAGE in page

    popup_back(settings, request_id, session.revision)
    assert session_of(settings, request_id).popup_error == ""


def test_t5_the_message_goes_away_with_the_next_answer(settings):
    answers = [QuestionAnswer(key="gap:apple parcel", option=ADD_CRITERION)]
    request_id = request_with(settings, 20, gaps=2, answers=answers, popup_index=1)
    press_next(settings, request_id, NOT_NEEDED, REASON)
    assert session_of(settings, request_id).popup_index == 0

    press_next(settings, request_id, NOT_NEEDED, REASON)

    session = session_of(settings, request_id)
    assert session.popup_index == 1 and session.popup_error == ""


def test_t6_an_own_answer_in_plain_words_takes_one_place(settings):
    request_id = request_with(settings, 19, gaps=3)

    press_next(settings, request_id, OWN_ANSWER, "it prints a warning")

    _refused(settings, request_id, FULL_LIST_MESSAGE, OWN_ANSWER, "it prints another warning")


def test_t6_two_plain_words_answers_take_two_places(settings):
    request_id = request_with(settings, 18, gaps=3)

    press_next(settings, request_id, OWN_ANSWER, "it prints a warning")
    press_next(settings, request_id, OWN_ANSWER, "it prints a warning")

    _refused(settings, request_id, FULL_LIST_MESSAGE, ADD_CRITERION)


@pytest.mark.parametrize("then", ["x" * 301, "."])
def test_finish_keeps_the_answer_when_the_ai_writes_a_criterion_that_does_not_fit(settings, then):
    request_id = request_with(settings, 5, gaps=1)
    reply = json.dumps({"criterion": f"Given a parcel, when it is sent, then {then}"})

    done = press_next(
        settings, request_id, OWN_ANSWER, "it prints a warning", client=PlainClient(reply)
    )

    assert len(done.record.acceptance_criteria) == 5
    assert any("it prints a warning" in line for line in done.record.out_of_scope)


def test_a_session_saved_before_g36_reads_with_no_card_message(settings):
    from pydantic_classes.da_request_record_models import UnderstandSession

    request_id = request_with(settings, 5, gaps=1)
    old = session_of(settings, request_id).model_dump(mode="json")
    del old["popup_error"]

    assert UnderstandSession.model_validate(old).popup_error == ""
