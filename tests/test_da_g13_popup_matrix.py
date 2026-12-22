"""G13 step 9h (P7-5): the popup flow matrix at callback level. Two questions open; Back and Next
keep the answer, close and reopen keep it, one "Your answers" line, Send waits for all."""

import json

import pytest

from agents import da_question_popup as qp
from agents import da_understand_flow as flow
from agents.da_llm_client import LLMReply
from agents.da_understand_answers import popup_back, popup_next
from db_table_functions.db_tbl_da_understand import get_session
from layouts import da_question_popup_layout as popup
from tests import da_play

pytestmark = pytest.mark.usefixtures("published_rulebook")

FIX_A = "It prints the text 'NO INPUT PROVIDED' as one plain sentence"
FIX_B = "The summary says the tool prints 'NO INPUT PROVIDED' when nothing is given"
REASON = "The legacy screen needs this exact wording"


class _Client:
    model = "fake"

    def complete(self, prompt, system=None):
        if prompt.startswith("You are the design advisor"):
            return LLMReply(text='{"advice": []}', provider="fake", model="fake")
        found = [] if FIX_A in prompt else [
            {"criterion": "AC-2", "rule": "CV-PY-003", "why": "Not plain", "fix": FIX_A},
            {"criterion": "SUMMARY", "rule": "CV-PY-003", "why": "Not plain", "fix": FIX_B},
        ]  # fmt: skip
        return LLMReply(text=json.dumps({"conflicts": found}), provider="fake", model="fake")


def _open(settings):
    view = da_play.to_checkpoint(settings)
    return flow.choose_option(
        settings, view.request.request_id, flow.PROCEED_OPTION, view.revision, client=_Client()
    )


def _questions(settings, rid):
    return qp.popup_questions(get_session(settings.db_path, rid))


def test_every_question_offers_its_kind_options_and_help(make_settings):
    settings = make_settings()
    rid = _open(settings).request.request_id
    for question in _questions(settings, rid):
        labels = [o.label for o in question.options]
        assert labels == [qp.USE_WORDING, qp.ASK_SENIOR, qp.OWN_ANSWER, qp.NEED_HELP]


def test_back_and_next_keep_the_answer_and_a_reopen_shows_it(make_settings):
    settings = make_settings()
    after = _open(settings)
    rid = after.request.request_id
    first, second = _questions(settings, rid)

    step = popup_next(settings, rid, qp.ASK_SENIOR, REASON, after.revision, key=first.key)
    back = popup_back(settings, rid, step.revision)
    session = get_session(settings.db_path, rid)  # a closed and reopened popup reads this
    assert session.popup_index == 0
    shown = {a.key: a for a in session.question_answers}
    assert shown[first.key].option == qp.ASK_SENIOR and shown[first.key].text == REASON
    assert qp.find_question(_questions(settings, rid), second.key, 0) == 1
    # the redrawn first question holds the saved answer and its reason box is visible
    modal = popup.question_modal(_questions(settings, rid), 0, shown)
    assert popup.box_for(qp.Option(qp.ASK_SENIOR, needs_reason=True))[1] is True
    assert REASON in str(modal.children)
    assert back.open_questions == 2  # nothing is applied before the last Next


def test_send_waits_until_every_question_is_answered_then_one_answers_line(make_settings):
    settings = make_settings()
    after = _open(settings)
    rid = after.request.request_id
    first, second = _questions(settings, rid)
    assert popup.send_hint(2) == "Answer the 2 open questions first"

    step = popup_next(settings, rid, "", "", after.revision, key=first.key, client=_Client())
    assert len(qp.unanswered(get_session(settings.db_path, rid))) == 1  # Send still off
    done = popup_next(settings, rid, "", "", step.revision, key=second.key, client=_Client())

    assert sum("Your answers" in m.text for m in done.messages) == 1
    assert qp.unanswered(get_session(settings.db_path, rid)) == []
