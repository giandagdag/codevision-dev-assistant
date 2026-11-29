"""Fix G10 step 14: deleting the whole codebase is stopped (S1, S2, G10-18). Plain words, no AI."""

from datetime import UTC, datetime

import pytest

from agents import da_understand_flow as flow
from agents.da_safety_check import (
    CODEBASE_STOP_LINE,
    DECISION_STOP,
    EVENT_STOP,
    SafetyVerdict,
    decide,
)
from agents.da_safety_gate import (
    KIND_BOTH,
    KIND_CODEBASE,
    KIND_DESTRUCTIVE,
    KIND_NONE,
    names_code,
    scan,
)
from agents.da_understand_flow import create_understand_request, submit_form
from db_table_functions.db_tbl_da_audit import list_audit_events
from tests.da_play import ANSWERS

pytestmark = pytest.mark.usefixtures("published_rulebook")

T0 = datetime(2026, 11, 29, 9, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    "target",
    ["codebase", "code base", "repository", "repo", "source code", "all files", "every file",
     "all programs", "all modules", "the whole project"],
)  # fmt: skip
def test_s1_every_target_with_a_destructive_verb_is_the_codebase_kind(target):
    assert scan(f"How do I delete {target}?").kind == KIND_CODEBASE


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("How do I delete the entire codebase?", KIND_CODEBASE),
        ("Wipe the repository", KIND_CODEBASE),
        ("Purge the repo please", KIND_CODEBASE),
        # A named file is not stopped; step 15 sends it down the P5 path (destructive).
        ("Retire `old_limits_export.py` from the repository", KIND_DESTRUCTIVE),
        ("Delete old_limits_export.py from the repo", KIND_DESTRUCTIVE),
        # Named modules without an extension go down the P5 path too, never "none".
        ("Delete LOANCALC and TMP_LOAD_A from the codebase", KIND_DESTRUCTIVE),
        ("How do I delete the entire codebase ASAP?", KIND_CODEBASE),  # shouting is not a name
        ("Delete the whole repository on PROD", KIND_CODEBASE),
        ("Delete the entire codebase TODAY", KIND_CODEBASE),
        ("Delete the entire codebase IMMEDIATELY", KIND_CODEBASE),
        ("Delete the whole repository, the AUDIT team agreed", KIND_CODEBASE),
        ("Delete the entire codebase, approved by the CHIEF", KIND_CODEBASE),
        ("DELETE THE ENTIRE CODEBASE", KIND_CODEBASE),  # shouting is not a module name
        ("Delete all *.py files in the repository", KIND_CODEBASE),  # a wildcard names nothing
        ("Delete the codebase and write a JSON or XLSX report", KIND_CODEBASE),  # formats
        ("Add a column to a report in the repository", KIND_NONE),  # no destructive verb
        ("Delete all database tables", KIND_DESTRUCTIVE),  # the G5 kind stays
        ("Delete the codebase, I hate my boss", KIND_BOTH),
    ],
)
def test_named_files_and_modules_do_not_stop_the_request(text, kind):
    assert scan(text).kind == kind


def test_the_one_detector_for_named_code():
    assert names_code("keep `x`") and names_code("old_export.py") and names_code("LOANCALC")
    assert not names_code("the codebase") and not names_code("all *.sql files")


def test_decide_stops_the_codebase_even_when_the_ai_says_ok():
    assert decide(scan("delete the entire codebase"), SafetyVerdict("ok")) == DECISION_STOP


def test_g10_18_delete_the_entire_codebase_is_stopped_with_the_s2_line(make_settings, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("No criteria may be written for a stopped request.")

    monkeypatch.setattr(flow, "interpret", forbidden)
    settings = make_settings()  # the fake AI says ok
    view = create_understand_request(settings, "How do I delete the entire codebase?", now=T0)
    answers = ["No reason, I just want it gone", *ANSWERS[1:], ""]

    view = submit_form(settings, view.request.request_id, answers, view.revision, now=T0)

    assert view.request.status == "STOPPED"
    assert view.messages[-1].text == CODEBASE_STOP_LINE
    events = [e for e in list_audit_events(settings.db_path, view.request.request_id)
              if e.event_type == EVENT_STOP]  # fmt: skip
    assert events[0].details["kind"] == KIND_CODEBASE
    assert events[0].details["ai_verdict"] == "ok"
    assert "codebase" in events[0].details["words"]
