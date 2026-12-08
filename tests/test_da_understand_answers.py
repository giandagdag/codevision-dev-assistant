"""G12 Q3/Q4 (step 14c): one consolidated message, answers applied in one go, one rule check."""

import json

import pytest

from agents import da_understand_flow as flow
from agents.da_llm_client import LLMReply
from agents.da_question_popup import popup_questions
from agents.da_understand_answers import popup_back, popup_next
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as page_callbacks
from callbacks.screen_callbacks.da_question_popup_callbacks import box_for_option
from db_table_functions.db_tbl_da_audit import list_audit_events
from db_table_functions.db_tbl_da_understand import UnderstandError, get_session
from layouts.da_developer_assistant_page import SEND_ID, render_workspace
from tests import da_play

pytestmark = pytest.mark.usefixtures("published_rulebook")

ADD = "Add the suggested criterion"
GAP_ONE = {
    "case": "no arguments",
    "question": "What should it do with no arguments?",
    "suggested_criterion": "Given no arguments, when the tool runs, then it prints NONE",
}
GAP_TWO = {
    "case": "empty file",
    "question": "What about an empty file?",
    "suggested_criterion": "Given an empty file, when the tool runs, then it prints EMPTY",
}


class GapsClient:
    """The rule check: each gap stays until a criterion names its last words."""

    model = "fake"

    def __init__(self, *gaps):
        self.gaps, self.calls = gaps, 0

    def complete(self, prompt, system=None):
        if prompt.startswith("You are the design advisor"):
            return LLMReply(text='{"advice": []}', provider="fake", model="fake")
        self.calls += 1
        open_ = [g for g in self.gaps if g["suggested_criterion"].split("then ")[-1] not in prompt]
        text = json.dumps({"conflicts": [], "uncovered": open_})
        return LLMReply(text=text, provider="fake", model="fake")


class ConflictAndGapsClient(GapsClient):
    """GapsClient plus one conflict on a criterion that never goes away."""

    def __init__(self, criterion, *gaps):
        super().__init__(*gaps)
        self.criterion = criterion

    def complete(self, prompt, system=None):
        reply = super().complete(prompt, system)
        if prompt.startswith("You are the design advisor"):
            return reply
        body = json.loads(reply.text)
        # The fix has a new quoted text, so it is not a pure reword (G13 L7).
        body["conflicts"] = [
            {"criterion": self.criterion, "rule": "CV-PY-003", "why": "Not plain",
             "fix": "Print 'No input'"}
        ]  # fmt: skip
        return LLMReply(text=json.dumps(body), provider="fake", model="fake")


@pytest.fixture
def settings(make_settings):
    return make_settings()


def _refused(settings, *gaps):
    client = GapsClient(*gaps)
    view = da_play.to_checkpoint(settings)
    view = flow.choose_option(
        settings, view.request.request_id, flow.PROCEED_OPTION, view.revision, client=client
    )
    return view, client


def _answer(settings, view, client, option, text=""):
    return popup_next(settings, view.request.request_id, option, text, view.revision, client)


def test_numbered_buttons_are_gone_and_send_waits_with_a_hint(settings):
    view, _ = _refused(settings, GAP_ONE, GAP_TWO)

    assert view.open_questions == 2 and view.popup_open
    old = ("Add this", "Not needed", "Change it myself")
    assert not any(choice.startswith(old) for choice in view.choices)
    assert _find(render_workspace(view), SEND_ID).disabled is True
    assert "Answer the 2 open questions first" in str(render_workspace(view))


def test_all_answers_make_one_message_and_one_rule_check(settings):
    view, client = _refused(settings, GAP_ONE, GAP_TWO)
    request_id, calls = view.request.request_id, client.calls
    before = len(view.record.acceptance_criteria)

    view = _answer(settings, view, client, ADD)
    assert client.calls == calls  # no AI call between questions
    assert view.popup_open and get_session(settings.db_path, request_id).popup_index == 1
    view = popup_back(settings, request_id, view.revision)
    assert get_session(settings.db_path, request_id).popup_index == 0
    view = _answer(settings, view, client, ADD)
    view = _answer(settings, view, client, "Not needed", "this file can never be empty here")

    said = [m.text for m in view.messages if m.text.startswith("Your answers:")]
    assert len(said) == 1
    assert "Gap 1: no arguments" in said[0] and "Gap 2: empty file" in said[0]
    assert client.calls == calls + 1  # the rule check ran once
    assert len(view.record.acceptance_criteria) == before + 1
    assert view.open_questions == 0 and not view.popup_open
    events = [e.event_type for e in list_audit_events(settings.db_path, request_id)]
    assert events.count("popup_answers_applied") == 1
    done = flow.choose_option(
        settings, request_id, flow.PROCEED_OPTION, view.revision, client=client
    )
    assert done.request.status == "CONFIRMED_FOR_DISCOVERY"


def test_a_short_reason_is_refused_and_nothing_is_saved(settings):
    view, client = _refused(settings, GAP_ONE)

    with pytest.raises(UnderstandError):
        _answer(settings, view, client, "Not needed", "no")

    session = get_session(settings.db_path, view.request.request_id)
    assert session.question_answers == [] and session.answered_gaps == []


def test_a_criterion_that_already_exists_is_not_added_twice(settings):
    twin = dict(GAP_ONE, case="zero arguments given")  # same suggestion, other words
    view, client = _refused(settings, GAP_ONE, twin)
    before = len(view.record.acceptance_criteria)

    view = _answer(settings, view, client, ADD)
    view = _answer(settings, view, client, ADD)

    assert len(view.record.acceptance_criteria) == before + 1
    said = [m.text for m in view.messages if m.text.startswith("Your answers:")][0]
    assert f"AC-{before + 1} already covers this" in said


def test_own_gap_answer_in_plain_words_is_refused_at_next_and_nothing_is_saved(settings):
    view, client = _refused(settings, GAP_ONE)

    with pytest.raises(UnderstandError, match="Given"):
        _answer(settings, view, client, "My own answer", "return an empty string")

    session = get_session(settings.db_path, view.request.request_id)
    assert session.revision == view.revision and session.question_answers == []
    own = "Given none, when it runs, then it prints NONE"
    done = _answer(settings, view, client, "My own answer", own)
    assert done.open_questions == 0  # the right shape is accepted and applied


def test_one_conflict_and_three_gaps_make_four_questions_asked_one_at_a_time(settings):
    gaps = [
        GAP_ONE,
        GAP_TWO,
        {"case": "bad flag", "question": "What about a bad flag?",
         "suggested_criterion": "Given a bad flag, when the tool runs, then it prints USAGE"},
    ]
    view = da_play.to_checkpoint(settings)
    request_id = view.request.request_id
    criterion = view.record.acceptance_criteria[1].id
    client = ConflictAndGapsClient(criterion, *gaps)
    view = flow.choose_option(
        settings, request_id, flow.PROCEED_OPTION, view.revision, client=client
    )
    session = get_session(settings.db_path, request_id)
    assert [q.kind for q in popup_questions(session)] == ["conflict", "gap", "gap", "gap"]
    assert view.open_questions == 4
    calls = client.calls

    ask = "Ask a senior for an exception"
    view = _answer(settings, view, client, ask, "the old screen needs it")
    view = _answer(settings, view, client, ADD)
    view = _answer(settings, view, client, ADD)
    assert client.calls == calls  # nothing asked of the AI until the last answer
    view = _answer(settings, view, client, "Not needed", "this flag cannot happen here")

    said = [m.text for m in view.messages if m.text.startswith("Your answers:")]
    assert len(said) == 1 and said[0].count("\n") == 4 and "Ask a senior" in said[0]
    assert client.calls == calls + 1
    assert view.request.status == "ESCALATION_REQUIRED"  # the senior ask opened one Inbox item


def test_the_popup_is_drawn_while_questions_are_open_and_the_box_follows_the_option(settings):
    view, _ = _refused(settings, GAP_ONE)
    state = {"request_id": view.request.request_id}

    page = page_callbacks._with_popup([], settings, view)

    assert len(page) == 1 and page[0].opened is True
    label, style = box_for_option(settings, state, "Not needed")
    assert style == {} and "reason" in label
    assert box_for_option(settings, state, ADD)[1] == {"display": "none"}


def _find(node, wanted):
    if isinstance(node, list | tuple):
        children = node
    elif getattr(node, "id", None) == wanted:
        return node
    else:
        children = getattr(node, "children", None)
        children = children if isinstance(children, list | tuple) else [children]
    for child in children:
        found = _find(child, wanted) if child is not None and not isinstance(child, str) else None
        if found is not None:
            return found
    return None
