"""G13 P7-1 (P7-a, P7-b): own gap answers in plain words are never refused."""

import json

import pytest

from agents.da_gap_answer import UNREADABLE_LINE
from agents.da_llm_client import LLMReply
from agents.da_understand_answers import popup_next
from db_table_functions.db_tbl_da_understand import get_session
from tests.da_old_shapes import OWN_GWT, own_gap_answer_session_request
from tests.test_da_understand_answers import GAP_ONE, GapsClient, _refused

pytestmark = pytest.mark.usefixtures("published_rulebook")
WORDS = "a string number like '18' is accepted as 18"
OWN = "My own answer"


class PlainClient(GapsClient):
    """The rule check as GapsClient; the plain-words call gets `reply`."""

    def __init__(self, reply, *gaps):
        super().__init__(*gaps)
        self.reply = reply

    def complete(self, prompt, system=None):
        if prompt.startswith("You are the wording helper"):
            return LLMReply(text=self.reply, provider="fake", model="fake")
        return super().complete(prompt, system)


@pytest.fixture
def settings(make_settings):
    return make_settings()


def _finish(settings, reply, text):
    client = PlainClient(reply, GAP_ONE)
    view, _ = _refused(settings, GAP_ONE)
    return popup_next(settings, view.request.request_id, OWN, text, view.revision, client), view


def test_plain_answer_becomes_one_criterion(settings):  # P7-b
    reply = json.dumps({"criterion": "Given '18' as text, when it runs, then it is read as 18"})
    done, before = _finish(settings, reply, WORDS)

    assert len(done.record.acceptance_criteria) == len(before.record.acceptance_criteria) + 1
    said = [m.text for m in done.messages if m.text.startswith("Your answers:")][0]
    assert WORDS in said and "read as 18" in said


def test_plain_answer_that_wants_no_check_is_a_not_needed_reason(settings):  # P7-a
    text = "no validation on the maximum age limit"
    done, before = _finish(settings, json.dumps({"not_needed": True}), text)

    assert len(done.record.acceptance_criteria) == len(before.record.acceptance_criteria)
    assert any(text in line for line in done.record.out_of_scope)
    said = [m.text for m in done.messages if m.text.startswith("Your answers:")][0]
    assert "Not needed" in said and text in said


def test_unreadable_reply_keeps_the_answer_and_says_so_once(settings):
    done, _ = _finish(settings, "not json at all", WORDS)

    assert any(WORDS in line for line in done.record.out_of_scope)
    assert [m.text for m in done.messages].count(UNREADABLE_LINE) == 1


def test_old_session_with_an_own_given_when_then_answer_still_reads(settings):
    request_id = own_gap_answer_session_request(settings)

    session = get_session(settings.db_path, request_id)

    assert session.question_answers[0].text == OWN_GWT
