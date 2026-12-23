"""Fix G36 Part D: one round of at most two gap questions while the criteria list is full (T9), and
requests saved before G36 still load and finish (T11)."""

import json

import pytest

from agents import da_understand_flow as flow
from agents.da_llm_client import LLMReply
from agents.da_question_popup import (
    ADD_CRITERION,
    NEED_HELP,
    NOT_NEEDED,
    REPLACE_CRITERION,
)
from agents.da_understand_rules import NOT_NEEDED_PREFIX, TRY_AGAIN_OPTION
from db_table_functions.da_db import begin_write, open_db
from pydantic_classes.da_request_record_models import QuestionAnswer
from tests.da_full_list import make_gap, press_next, request_with, session_of
from tests.test_da_understand_answers import GapsClient

pytestmark = pytest.mark.usefixtures("published_rulebook")
REASON = "this parcel is never sent"
LEFT_OUT = "The criteria list is full, so I did not ask about: "


@pytest.fixture
def settings(make_settings):
    return make_settings()


def _gaps_client(*numbers: int) -> GapsClient:
    """The rule check that finds these made-up gaps every time."""
    gaps = [make_gap(n) for n in numbers]
    return GapsClient(
        *(
            {"case": g.case, "question": g.question, "suggested_criterion": g.suggested_criterion}
            for g in gaps
        )
    )


class UnreadableClient(GapsClient):
    def complete(self, prompt, system=None):
        return LLMReply(text="no idea", provider="fake", model="fake")


def _cases(settings, request_id):
    return [g.case for g in session_of(settings, request_id).gaps]


def _left_out(view):
    return [m.text for m in view.messages if m.text.startswith(LEFT_OUT)]


def _press(settings, request_id, option, client):
    revision = session_of(settings, request_id).revision
    return flow.choose_option(settings, request_id, option, revision, client=client)


def test_t9_two_gaps_then_none_with_one_chat_line_and_confirm_is_free(settings):
    request_id = request_with(settings, 19, gaps=1)
    client = _gaps_client(1, 2, 3, 4)

    # the answer takes the last place, so the check that follows finds a full list
    view = press_next(settings, request_id, ADD_CRITERION, client=client)
    assert _cases(settings, request_id) == ["bridge parcel", "candle parcel"]  # D1
    assert view.open_questions == 2 and _left_out(view) == []

    press_next(settings, request_id, NOT_NEEDED, REASON, client=client)
    text = make_gap(2).suggested_criterion
    view = press_next(
        settings, request_id, REPLACE_CRITERION, text, client=client, pick="AC-5"
    )
    assert view.open_questions == 0  # D2, G36-6
    assert _left_out(view) == [f"{LEFT_OUT}desert parcel, engine parcel."]

    done = _press(settings, request_id, flow.PROCEED_OPTION, client)
    assert done.request.status == "CONFIRMED_FOR_DISCOVERY"


def test_t9_with_room_again_gaps_are_asked_as_normal(settings):
    request_id = request_with(
        settings, 19, gaps=0, step="checkpoint", rule_check_state="not_run",
        full_gap_round_done=True,
    )  # fmt: skip

    view = _press(settings, request_id, flow.PROCEED_OPTION, _gaps_client(0, 1, 2))

    assert view.open_questions == 3 and _left_out(view) == []
    assert session_of(settings, request_id).full_gap_round_done is False  # D3


def test_i_need_help_does_not_end_the_round(settings):
    request_id = request_with(settings, 20, gaps=2)
    client = _gaps_client(0, 1, 2)

    press_next(settings, request_id, NOT_NEEDED, REASON, client=client)
    view = press_next(settings, request_id, NEED_HELP, "please help", client=client)

    assert _cases(settings, request_id) != [] and _left_out(view) == []
    assert session_of(settings, request_id).full_gap_round_done is False


def test_the_round_ends_on_the_older_button_path_with_the_last_gap(settings):
    request_id = request_with(settings, 20, gaps=2)
    for done in (False, True):
        revision = session_of(settings, request_id).revision
        flow.gap_not_needed(settings, request_id, f"{NOT_NEEDED_PREFIX}1", REASON, revision)
        assert session_of(settings, request_id).full_gap_round_done is done


def test_a_list_with_room_starts_no_round(settings):
    request_id = request_with(settings, 5, gaps=1)

    press_next(settings, request_id, NOT_NEEDED, REASON, client=GapsClient())

    assert session_of(settings, request_id).full_gap_round_done is False


def test_a_failed_check_keeps_the_round_and_names_no_case(settings):
    request_id = request_with(settings, 20, gaps=1)
    view = press_next(settings, request_id, NOT_NEEDED, REASON, client=UnreadableClient())
    assert _left_out(view) == [] and TRY_AGAIN_OPTION in view.choices

    view = _press(settings, request_id, TRY_AGAIN_OPTION, _gaps_client(3))

    assert view.open_questions == 0 and _left_out(view) == [f"{LEFT_OUT}desert parcel."]


def test_t11_a_request_saved_before_g36_loads_and_finishes(settings):
    answers = [QuestionAnswer(key="gap:apple parcel", option=ADD_CRITERION)]
    request_id = request_with(settings, 11, gaps=2, answers=answers, popup_index=1)
    _write_as_before_g36(settings, request_id)

    client = GapsClient()
    view = press_next(settings, request_id, NOT_NEEDED, REASON, client=client)
    assert len(view.record.acceptance_criteria) == 12  # the open card kept its saved answer
    done = _press(settings, request_id, flow.PROCEED_OPTION, client)

    assert done.request.status == "CONFIRMED_FOR_DISCOVERY"


def _write_as_before_g36(settings, request_id):
    """Take the new fields out of the saved session, as a version before G36 wrote it."""
    with open_db(settings.db_path) as conn:
        begin_write(conn)
        row = conn.execute(
            "SELECT session FROM da_understand_sessions WHERE request_id = ?", (request_id,)
        ).fetchone()
        saved = json.loads(row["session"])
        for name in ("popup_error", "full_gap_round_done"):
            del saved[name]
        for answer in saved["question_answers"]:
            del answer["criterion"]
        conn.execute(
            "UPDATE da_understand_sessions SET session = ? WHERE request_id = ?",
            (json.dumps(saved), request_id),
        )
