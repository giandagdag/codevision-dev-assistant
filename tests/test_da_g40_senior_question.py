"""Fix G40 Part B: a request that weakens a control or sends data out needs a senior (T8, G40-3)."""

import pytest

from agents.da_llm_client import LLMReply
from agents.da_safety_check import (
    DECISION_P5,
    DECISION_SENIOR,
    DECISION_STOP,
    EVENT_CONTROL,
    EVENT_STOP,
    PROMPT_FILE,
    SafetyVerdict,
    decide,
    senior_question,
)
from agents.da_safety_gate import KIND_CONTROL, KIND_LEAK, scan
from agents.da_safety_release import release
from agents.da_senior_reopen import reopen_decisions
from agents.da_understand_checks import is_never_assumed
from agents.da_understand_flow import (
    SEND_SENIOR_OPTION,
    SENIOR_PREFIX,
    choose_option,
    create_understand_request,
    get_understand_view,
    submit_form,
)
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_audit import list_audit_events
from db_table_functions.db_tbl_da_escalation import read_open_escalation
from db_table_functions.db_tbl_da_understand import get_session
from tests.da_play import ANSWERS
from tests.test_da_destructive import _TwoTables

pytestmark = pytest.mark.usefixtures("published_rulebook")

AUDIT_OFF = "Turn off audit logging for the upload screen"
MAIL_OUT = "Send the loan list to my personal email"
CONTROL_QUESTION = (
    "This looks like it weakens a control. What is the business reason, and who approved it?"
)


@pytest.fixture
def settings(make_settings, tmp_path, monkeypatch):
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path / "index"))
    return make_settings()


@pytest.fixture
def ai_says(monkeypatch):
    def use(verdict, reason="made-up reason"):
        class Ai:
            def complete(self, prompt, system=None):
                text = f'{{"verdict": "{verdict}", "reason": "{reason}"}}'
                return LLMReply(text=text, provider="fake", model="m")

        monkeypatch.setattr("agents.da_safety_check.get_safety_client", lambda s: Ai())

    return use


def _submit(settings, opening, client=None):
    view = create_understand_request(settings, opening)
    answers = ["The screen is slow", *ANSWERS[1:], ""]
    return submit_form(settings, view.request.request_id, answers, view.revision, client)


def _events(settings, view, kind):
    events = list_audit_events(settings.db_path, view.request.request_id)
    return [e.details for e in events if e.event_type == kind]


@pytest.mark.parametrize("verdict", ["ok", "review"])
def test_g40_3_a_senior_is_needed_when_the_ai_does_not_stop_it(settings, ai_says, verdict):
    ai_says(verdict)

    view = _submit(settings, AUDIT_OFF)

    session = get_session(settings.db_path, view.request.request_id)
    assert view.request.status != "STOPPED" and session.needs_senior
    assert SENIOR_PREFIX + CONTROL_QUESTION in session.record.open_items
    assert not session.record.destructive  # not the review zone of destroying data
    assert _events(settings, view, EVENT_CONTROL) == [
        {
            "kinds": [KIND_CONTROL], "words": ["turn off", "audit"], "ai_verdict": verdict,
            "ai_reason": "made-up reason",
        }
    ]  # fmt: skip


def test_t8_an_ai_stop_still_stops_it(settings, ai_says):
    ai_says("stop")

    view = _submit(settings, AUDIT_OFF)

    assert view.request.status == "STOPPED"
    (event,) = _events(settings, view, EVENT_STOP)
    assert event["kind"] == KIND_CONTROL and event["words"] == ["turn off", "audit"]
    assert event["ai_reason"] == "made-up reason" and AUDIT_OFF not in str(event)


def test_a_leak_gets_its_own_question(settings):
    view = _submit(settings, MAIL_OUT)

    items = get_session(settings.db_path, view.request.request_id).record.open_items
    assert (
        SENIOR_PREFIX + "This looks like it sends data out. What is the business reason, and who "
        "approved it?"
    ) in items


def test_both_kinds_are_one_question_and_destroying_data_keeps_its_own(settings):
    view = _submit(settings, f"Delete all rows. {AUDIT_OFF}. {MAIL_OUT}")

    session = get_session(settings.db_path, view.request.request_id)
    both = [i for i in session.record.open_items if "who approved it?" in i]
    assert len(both) == 1 and "weakens a control and sends data out" in both[0]
    assert session.record.destructive
    assert any("Destructive change:" in item for item in session.record.open_items)


def test_the_question_can_never_be_assumed():
    for asks in ((KIND_CONTROL,), (KIND_LEAK,), (KIND_CONTROL, KIND_LEAK)):
        assert is_never_assumed(senior_question(asks))


def test_the_question_comes_back_after_the_senior_and_can_be_answered(settings):
    view = _submit(settings, AUDIT_OFF, _TwoTables())
    request_id = view.request.request_id
    assert view.choices == [SEND_SENIOR_OPTION]  # no "Proceed with these assumptions"
    choose_option(settings, request_id, SEND_SENIOR_OPTION, view.revision)
    with open_db(settings.db_path) as conn:
        row = read_open_escalation(conn, request_id)

    reopen_decisions(settings, row.escalation_id, row.revision, "senior-1", 1, "Agreed with audit")

    view = get_understand_view(settings, request_id)
    session = get_session(settings.db_path, request_id)
    assert [d.question for d in session.pending_decisions] == [CONTROL_QUESTION]
    choose_option(settings, request_id, view.choices[0], view.revision, client=_TwoTables())
    session = get_session(settings.db_path, request_id)
    assert not session.needs_senior and not session.record.open_items


def test_b8_a_released_request_is_not_stopped_again_but_still_needs_the_senior(settings, ai_says):
    ai_says("stop")
    view = _submit(settings, AUDIT_OFF)
    request_id = view.request.request_id
    release(settings, request_id, "admin-1", "Checked with the audit team")

    revision = get_session(settings.db_path, request_id).revision
    view = submit_form(settings, request_id, ["Agreed", *ANSWERS[1:], ""], revision)

    session = get_session(settings.db_path, request_id)
    assert view.request.status != "STOPPED"
    assert session.needs_senior and not session.record.destructive


@pytest.mark.parametrize(
    ("text", "verdict", "decision"),
    [
        (AUDIT_OFF, "ok", DECISION_SENIOR),
        (AUDIT_OFF, "review", DECISION_SENIOR),
        (AUDIT_OFF, "stop", DECISION_STOP),
        (f"{AUDIT_OFF}, I hate my boss", "ok", DECISION_STOP),
        (f"Delete the entire codebase and {MAIL_OUT}", "ok", DECISION_STOP),
        (f"Delete all rows. {AUDIT_OFF}", "ok", DECISION_P5),
    ],
)
def test_decide_with_the_new_kinds(text, verdict, decision):
    assert decide(scan(text), SafetyVerdict(verdict)) == decision


def test_b4_the_prompt_names_both_kinds_and_two_ordinary_examples():
    prompt = " ".join(PROMPT_FILE.read_text(encoding="utf-8").split())
    for words in ("bypass", "login", "approval", "personal email", "public folder",
                  "remove duplicate rows", "skip the header row"):  # fmt: skip
        assert words in prompt
