"""G16-8: with the card, "I need help" plus a rule exception in one round make one Inbox item."""

import pytest

from agents import da_question_popup as qp
from agents.da_understand_answers import popup_next
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_escalation import read_open_escalation
from db_table_functions.db_tbl_da_understand import get_session
from tests.test_da_g13_help import _Client, _open

pytestmark = pytest.mark.usefixtures("published_rulebook")


def test_g16_8_help_and_an_exception_in_one_round_give_one_inbox_item(make_settings):
    settings = make_settings()
    after = _open(settings)
    rid = after.request.request_id
    questions = qp.popup_questions(get_session(settings.db_path, rid))

    step = popup_next(
        settings, rid, qp.NEED_HELP, "please look", after.revision, key=questions[0].key
    )
    popup_next(
        settings, rid, qp.ASK_SENIOR, "The business needs this wording today", step.revision,
        client=_Client(), key=questions[1].key,
    )  # fmt: skip

    with open_db(settings.db_path) as conn:
        row = read_open_escalation(conn, rid)
    assert row is not None and len(row.exception_asks) == 1
    assert any("please look" in reason for reason in row.reasons)
