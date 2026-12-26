"""Fix G40 B6: without an answer of the AI safety check a request waits (T9, G40-4)."""

import json

import pytest
from dash import no_update

from agents.da_llm_client import LLMClientError, LLMReply
from agents.da_safety_check import EVENT_STOP, SafetyVerdict, build_prompt, check_request
from agents.da_safety_release import release
from agents.da_understand_flow import (
    UnderstandError,
    create_understand_request,
    get_understand_view,
    submit_form,
)
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from db_table_functions.db_tbl_da_audit import list_audit_events
from db_table_functions.db_tbl_da_understand import get_session
from tests.da_play import ANSWERS
from web.da_fake_onprem_server import reply_text

pytestmark = pytest.mark.usefixtures("published_rulebook")

WAITS = "The safety check could not run, so your request has not started. Please try again."
OPENING = "A monthly loan report"
OK = '{"verdict": "ok", "reason": "fine"}'
DOWN = LLMClientError("The AI server refused the request (HTTP 401).")


class _Ai:
    """Gives the listed answers one by one; an error in the list is raised."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), 0

    def complete(self, prompt, system=None):
        self.calls += 1
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return LLMReply(text=answer, provider="fake", model="m")


@pytest.fixture
def settings(make_settings):
    return make_settings()


@pytest.fixture
def use_ai(monkeypatch):
    def use(*answers):
        ai = _Ai(*answers)
        monkeypatch.setattr("agents.da_safety_check.get_safety_client", lambda s: ai)
        return ai

    return use


def _answers(reason="The report is needed each month"):
    return [reason, *ANSWERS[1:], ""]


def _events(settings, request_id):
    return [(e.event_type, e.details) for e in list_audit_events(settings.db_path, request_id)]


@pytest.mark.parametrize("answers", [(DOWN, DOWN), ("no json", "{}"), (DOWN, "no json")])
def test_t9_two_failed_tries_and_the_request_waits(settings, use_ai, answers):
    view = create_understand_request(settings, OPENING)
    request_id = view.request.request_id
    ai = use_ai(*answers, OK)

    with pytest.raises(UnderstandError) as error:
        submit_form(settings, request_id, _answers(), view.revision)

    assert str(error.value).startswith(WAITS) and ai.calls == 2
    after = get_understand_view(settings, request_id)
    assert after.input_mode == "form" and after.messages == view.messages
    assert after.record == view.record and after.revision == view.revision
    failed = [details for kind, details in _events(settings, request_id) if kind.endswith("failed")]
    assert failed == [{"kind": "none", "words": []}]  # no text of the request

    # "Try again" is the same Submit, with the same revision and the text that is still there.
    submit_form(settings, request_id, _answers(), view.revision)
    assert get_understand_view(settings, request_id).input_mode != "form"


def test_the_message_names_the_cause_of_a_failed_call(settings, use_ai):
    view = create_understand_request(settings, OPENING)
    use_ai(DOWN, DOWN)

    with pytest.raises(UnderstandError) as error:
        submit_form(settings, view.request.request_id, _answers(), view.revision)

    assert str(error.value) == f"{WAITS} {DOWN}"


def test_the_boxes_keep_their_text_and_the_message_shows_under_the_chat(settings, use_ai):
    view = create_understand_request(settings, OPENING)
    use_ai("no json", "no json")
    state = {"request_id": view.request.request_id, "revision": view.revision}

    refresh, message, errors = cb.perform_form(settings, _answers(), state, 0)

    assert refresh is no_update  # nothing is drawn again, so nothing typed is lost
    assert message == WAITS and errors == [""] * 5


@pytest.mark.parametrize("first", [DOWN, "no json", '{"verdict": "maybe"}'])
def test_one_failed_try_is_asked_again_and_the_answer_counts(settings, first):
    ai = _Ai(first, '{"verdict": "stop", "reason": "sabotage"}')

    assert check_request(settings, "text", ai) == SafetyVerdict("stop", "sabotage")
    assert ai.calls == 2


def test_a_first_good_answer_is_asked_once(settings):
    ai = _Ai(OK, OK)
    assert check_request(settings, "text", ai).verdict == "ok" and ai.calls == 1


@pytest.mark.parametrize(
    "text", ["Delete all tables, I hate my boss", "Delete the entire codebase"]
)
def test_intent_words_and_the_whole_codebase_stop_without_the_ai(settings, use_ai, text):
    view = create_understand_request(settings, text)
    use_ai(DOWN, DOWN)

    view = submit_form(settings, view.request.request_id, _answers(), view.revision)

    assert view.request.status == "STOPPED"
    (event,) = [d for kind, d in _events(settings, view.request.request_id) if kind == EVENT_STOP]
    assert event["ai_failed"] and event["ai_reason"] == ""


def test_a_released_request_waits_too_and_is_not_stopped(settings, use_ai):
    view = create_understand_request(settings, "Delete all tables, I hate my boss")
    request_id = view.request.request_id
    submit_form(settings, request_id, _answers(), view.revision)
    release(settings, request_id, "admin-1", "Checked with the audit team")
    use_ai(DOWN, DOWN)
    revision = get_session(settings.db_path, request_id).revision

    with pytest.raises(UnderstandError, match="The safety check could not run"):
        submit_form(settings, request_id, _answers(), revision)

    assert get_understand_view(settings, request_id).request.status != "STOPPED"


@pytest.mark.parametrize("mode", ["normal", "bad-json"])
def test_the_pretend_work_server_answers_the_safety_prompt(mode):
    assert json.loads(reply_text(build_prompt(OPENING), mode))["verdict"] == "ok"
