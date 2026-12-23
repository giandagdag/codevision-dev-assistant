"""Fix G36 Part C, the card: what it draws, what Next sends, and the merge callback."""

import json

import pytest
from dash.exceptions import PreventUpdate

from agents import da_merge_criteria as merge
from agents import da_understand_answers as answers
from agents.da_admin_labels import raw_names_in
from agents.da_llm_client import LLMReply
from agents.da_question_popup import (
    ADD_CRITERION,
    FULL_LIST_LINE,
    MERGE_CRITERION,
    NOT_NEEDED,
    REPLACE_CRITERION,
)
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as page_callbacks
from callbacks.screen_callbacks import da_question_popup_callbacks as cb
from layouts import da_question_popup_layout as popup
from pydantic_classes.da_request_record_models import QuestionAnswer
from tests.da_full_list import make_gap, request_with, session_of
from tests.test_da_admin_label_scan import CODE_NAMES
from tests.test_da_g36_full_list import JOINED
from tests.test_da_question_popup_layout import _find

pytestmark = pytest.mark.usefixtures("published_rulebook")
REASON = "this parcel is never sent"
KEY = "gap:apple parcel"
SUGGESTED = make_gap(0).suggested_criterion


@pytest.fixture
def settings(make_settings):
    return make_settings()


def _drawn(settings, request_id):
    from agents.da_understand_flow import get_understand_view

    view = get_understand_view(settings, request_id)
    return page_callbacks._with_popup([], settings, view)[0]


def _state(settings, request_id):
    return {"request_id": request_id, "revision": session_of(settings, request_id).revision}


def _next(settings, request_id, option, text="", pick="", criterion=""):
    return cb.perform_popup(
        settings, popup.QUESTION_NEXT_ID, option, text, _state(settings, request_id), 0, KEY,
        pick, criterion,
    )  # fmt: skip


def test_g36_2_a_full_list_card_shows_the_line_the_answers_and_the_criteria(settings):
    request_id = request_with(settings, 20, gaps=1)

    card = _drawn(settings, request_id)

    page = str(card)
    assert FULL_LIST_LINE in page and ADD_CRITERION not in page
    options = _find(card, popup.QUESTION_OPTIONS_ID)
    assert options.value is None  # nothing is picked for him
    pick = _find(card, popup.QUESTION_PICK_ID)
    assert [line["value"] for line in pick.data] == [f"AC-{n}" for n in range(1, 21)]
    assert all(line["label"].startswith(f"{line['value']}: Given ") for line in pick.data)
    assert all(len(line["label"]) <= popup.PICK_TEXT_MAX for line in pick.data)
    full = _find(card, popup.QUESTION_FULL_ID).data
    assert full["suggested"] == SUGGESTED and full["texts"]["AC-3"].startswith("Given a parcel")
    assert _find(card, popup.QUESTION_PICK_BOX_ID).style == {"display": "none"}


def test_a_card_with_room_looks_as_before_and_hides_the_new_parts(settings):
    request_id = request_with(settings, 5, gaps=1)

    card = _drawn(settings, request_id)

    assert ADD_CRITERION in str(card) and FULL_LIST_LINE not in str(card)
    assert _find(card, popup.QUESTION_PICK_BOX_ID).style == {"display": "none"}


def test_a_saved_merge_is_drawn_again_in_its_own_box(settings):
    saved = QuestionAnswer(key=KEY, option=MERGE_CRITERION, text=JOINED, criterion="AC-3")
    request_id = request_with(settings, 20, gaps=2, answers=[saved])

    card = _drawn(settings, request_id)

    assert _find(card, popup.QUESTION_PICK_ID).value == "AC-3"
    assert _find(card, popup.QUESTION_CRITERION_ID).value == JOINED
    assert _find(card, popup.QUESTION_PICK_BOX_ID).style == {}
    assert "the label shows code L3" in _find(card, popup.QUESTION_OLD_ID).children
    assert _find(card, popup.QUESTION_TEXT_ID).value == ""


@pytest.mark.parametrize(
    "option, text", [(REPLACE_CRITERION, SUGGESTED), (MERGE_CRITERION, JOINED)]
)
def test_next_sends_the_criterion_box_for_replace_and_merge(settings, option, text):
    request_id = request_with(settings, 20, gaps=2)

    done = _next(settings, request_id, option, "an old reason", "AC-3", text)

    assert done == (1, "", "")
    (saved,) = session_of(settings, request_id).question_answers
    assert (saved.option, saved.text, saved.criterion) == (option, text, "AC-3")


def test_a_suggested_criterion_is_never_sent_as_a_reason(settings):
    request_id = request_with(settings, 20, gaps=2)

    _, _, error = _next(settings, request_id, NOT_NEEDED, "", "AC-3", SUGGESTED)
    assert "at least 10 characters" in error
    _next(settings, request_id, NOT_NEEDED, REASON, "AC-3", SUGGESTED)

    (saved,) = session_of(settings, request_id).question_answers
    assert saved.text == REASON and saved.criterion == ""


def test_the_reason_box_is_hidden_for_replace_and_merge(settings):
    request_id = request_with(settings, 20, gaps=1)
    state = _state(settings, request_id)

    for option in (REPLACE_CRITERION, MERGE_CRITERION):
        assert cb.box_for_option(settings, state, option, KEY)[1] == {"display": "none"}
    assert cb.box_for_option(settings, state, NOT_NEEDED, KEY)[1] == {}


class MergeClient:
    model = "fake"

    def __init__(self, reply):
        self.reply = reply

    def complete(self, prompt, system=None):
        if isinstance(self.reply, Exception):
            raise self.reply
        return LLMReply(text=json.dumps(self.reply), provider="fake", model="fake")


def _ask(settings, request_id, monkeypatch, reply, pick="", key=KEY):
    monkeypatch.setattr(merge, "get_understand_client", lambda *args: MergeClient(reply))
    ask = {"n": 7, "key": key, "pick": pick}
    return cb.perform_merge(settings, ask, _state(settings, request_id))


def test_t3a_the_reply_carries_the_number_of_its_ask_and_nothing_is_saved(settings, monkeypatch):
    request_id = request_with(settings, 20, gaps=1)
    before = session_of(settings, request_id)

    reply = _ask(settings, request_id, monkeypatch, {"criterion": "AC-3", "text": JOINED})

    assert reply == {"n": 7, "key": KEY, "criterion": "AC-3", "text": JOINED, "message": ""}
    assert session_of(settings, request_id) == before


def test_g36_8_an_unexpected_error_gives_the_old_text_to_edit(settings, monkeypatch):
    request_id = request_with(settings, 20, gaps=1)

    reply = _ask(settings, request_id, monkeypatch, RuntimeError("a private word"), "AC-4")

    assert reply["criterion"] == "AC-4" and reply["message"] == merge.FAILED_MESSAGE
    assert "code L4" in reply["text"]


def test_no_good_match_is_said_on_the_card(settings, monkeypatch):
    request_id = request_with(settings, 20, gaps=1)

    reply = _ask(settings, request_id, monkeypatch, {"no_match": True})

    assert reply["message"] == merge.NO_MATCH_MESSAGE and reply["text"] == ""


@pytest.mark.parametrize("key", ["gap:another case", "approach:colour"])
def test_a_question_that_is_gone_says_so_and_does_not_call_the_ai(settings, monkeypatch, key):
    request_id = request_with(settings, 20, gaps=1)

    reply = _ask(settings, request_id, monkeypatch, AssertionError("called"), key=key)

    assert reply["message"] == answers.NOT_FOUND and reply["n"] == 7


def test_only_the_owner_can_ask_for_a_merge(settings, monkeypatch):
    request_id = request_with(settings, 20, gaps=1)
    asked = []
    monkeypatch.setattr(cb, "owner_or_refuse", lambda s, rid, action: asked.append(action))
    monkeypatch.setattr(cb, "merge_proposal", lambda *args: pytest.fail("called"))

    with pytest.raises(PreventUpdate):
        cb.perform_merge(
            settings, {"n": 1, "key": KEY, "pick": ""}, _state(settings, request_id)
        )
    assert asked == ["perform_merge"]
    for no_ask in (None, popup.NO_MERGE):  # a card that was just drawn
        with pytest.raises(PreventUpdate):
            cb.perform_merge(settings, no_ask, _state(settings, request_id))
    assert asked == ["perform_merge"]  # and no refusal is audited for it


def test_the_new_words_show_no_raw_names():
    words = [
        popup.PICK_LABEL, popup.PICK_PLACEHOLDER, popup.CRITERION_BOX_LABEL, popup.OLD_TEXT_LABEL,
        popup.MERGING_TEXT, FULL_LIST_LINE, REPLACE_CRITERION, MERGE_CRITERION,
        merge.NO_MATCH_MESSAGE, merge.FAILED_MESSAGE, answers.PICK_FIRST, answers.PICK_TAKEN,
        answers.ONLY_SUCCESS,
    ]  # fmt: skip

    assert not [line for line in words if raw_names_in(line, CODE_NAMES)]
