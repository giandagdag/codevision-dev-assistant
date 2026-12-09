"""G13 step 9b (Q4): "I need help" on every question. It is not an answer; on Finish all help
asks and exceptions go as one Inbox item."""

import json

import pytest

from agents import da_question_popup as qp
from agents import da_understand_flow as flow
from agents.da_llm_client import LLMReply
from agents.da_understand_answers import popup_next
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_escalation import read_open_escalation
from db_table_functions.db_tbl_da_understand import get_session
from layouts import da_question_popup_layout as popup
from tests import da_play

pytestmark = pytest.mark.usefixtures("published_rulebook")

FIX_A = "It prints the text 'NO INPUT PROVIDED' as one plain sentence"
FIX_B = "The summary says the tool prints 'NO INPUT PROVIDED' when nothing is given"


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


def _row(settings, request_id):
    with open_db(settings.db_path) as conn:
        return read_open_escalation(conn, request_id)


def test_every_question_has_the_help_option_and_a_note_box():
    from agents.da_question_popup import Option

    option = Option(qp.NEED_HELP, help=True)
    assert popup.box_for(option) == (popup.HELP_BOX_LABEL, True)
    assert popup.box_for(None)[1] is False


def test_help_and_an_exception_make_one_inbox_item_and_help_stays_open(make_settings):  # G13-12
    settings = make_settings()
    after = _open(settings)
    rid = after.request.request_id
    questions = qp.popup_questions(get_session(settings.db_path, rid))
    assert len(questions) == 2
    assert all(q.options[-1].label == qp.NEED_HELP for q in questions)

    step = popup_next(
        settings, rid, qp.NEED_HELP, "please look", after.revision, key=questions[0].key
    )
    done = popup_next(
        settings, rid, qp.ASK_SENIOR, "The business needs this wording today", step.revision,
        client=_Client(), key=questions[1].key,
    )  # fmt: skip

    row = _row(settings, rid)
    assert row is not None and len(row.exception_asks) == 1
    assert any("please look" in reason for reason in row.reasons)
    assert done.open_questions >= 1  # the helped question is still open
    session = get_session(settings.db_path, rid)
    assert qp.NEED_HELP not in [a.option for a in session.question_answers]
