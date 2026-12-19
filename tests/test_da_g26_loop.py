"""Fix G26 G26-1, G26-3, G26-4: a whole fake build, with the code-tests reply changed."""

import re

import pytest

from agents import da_build_agent as agent
from agents import da_code_tests as code_tests
from agents.da_test_report import (
    CODE_TESTS_AFTER_B,
    RERUN_REASON,
    code_tests_missing_text,
    code_tests_sentence,
)
from agents.da_test_report_pdf import report_pdf
from agents.da_test_report_view import get_report
from pydantic_classes.da_build_models import LayerBResult, TestOutcome
from tests.da_build_play import RecordingFactory, progress_of, ready_with_workspace, rounds_of
from tests.da_old_shapes import report_before_g26_without_code_tests
from tests.test_da_build_loop import build

pytestmark = pytest.mark.usefixtures("published_rulebook")


@pytest.fixture
def settings(make_settings):
    return make_settings()


@pytest.fixture
def request_id(settings):
    return ready_with_workspace(settings)[0]


def test_g26_1_the_comment_form_is_accepted_run_and_shown_with_evidence(
    settings, request_id, monkeypatch
):
    original = code_tests.scripted_code_tests_reply

    def comment_form(prompt, switches):  # the B1 shape: Targets as a comment, no docstring
        text = original(prompt, switches)
        return re.sub(r'^( +)"""(Targets: .*?)"""$', r"\1# \2", text, flags=re.MULTILINE)

    monkeypatch.setattr(code_tests, "scripted_code_tests_reply", comment_form)

    build(settings, request_id, RecordingFactory())

    ran = [item for item in rounds_of(settings, request_id) if item.code_tests is not None]
    assert ran and ran[-1].code_tests_note == ""
    assert "Targets:" in ran[-1].code_tests.source and "# Targets" not in ran[-1].code_tests.source
    code = next(s for s in get_report(settings, request_id, 1)["sections"] if s["key"] == "code")
    assert code["rows"] and code["rows"][0]["evidence"] and code["note"] == ""


def test_g26_3_a_reply_refused_twice_is_said_in_the_chat_the_tab_and_the_pdf(
    settings, request_id, monkeypatch
):
    monkeypatch.setattr(code_tests, "scripted_code_tests_reply", lambda prompt, switches: "x = (")

    build(settings, request_id, RecordingFactory())

    rounds = rounds_of(settings, request_id)
    later = [item for item in rounds if item.layer_b is not None and item.layer_b.ok]
    assert later and all(item.code_tests is None for item in later)
    note = later[-1].code_tests_note
    assert note.startswith("the reply was refused twice")
    lines = [item.text for item in progress_of(settings, request_id)]
    assert code_tests_sentence(note) in lines  # the build note in the chat
    report = get_report(settings, request_id, 1)
    code = next(s for s in report["sections"] if s["key"] == "code")
    assert code["rows"] == [] and code["note"] == code_tests_sentence(note)
    assert b"Code tests could not be written this round" in report_pdf(report)


def test_g26_old_data_a_report_before_g26_says_the_reason_was_not_recorded(
    settings, monkeypatch
):
    request_id = report_before_g26_without_code_tests(settings, monkeypatch)

    report = get_report(settings, request_id, 1)

    code = next(s for s in report["sections"] if s["key"] == "code")
    assert code["rows"] == []
    assert code["note"].endswith("(reason not recorded: build before G26).")
    assert b"reason not recorded: build before G26" in report_pdf(report)


def test_g26_cleanup_keeps_a_hash_inside_a_string_and_a_comment_above_the_docstring():
    source = (
        "class T:\n"
        "    def test_c1_a(self):\n"
        '        x = "#1"  # Targets: src/a.py:f words here\n'
        "    def test_c2_b(self):\n"
        "        # Targets: src/a.py:g other words\n"
        '        """Checks g."""\n'
        "        pass\n"
    )

    moved = code_tests.move_targets_comments(source)

    assert 'x = "#1"' in moved and "# Targets" not in moved
    assert moved.count("Targets: src/a.py:") == 2
    assert 'Checks g.\n        Targets: src/a.py:g other words"""' in moved
    compile(moved, "t", "exec")


def test_g26_cleanup_cuts_only_the_comment_on_the_def_line():
    source = (
        "class T:\n"
        "    def test_c1_a(self):  # Targets: src/a.py:f words here\n"
        "        pass\n"
    )

    moved = code_tests.move_targets_comments(source)

    assert "def test_c1_a(self):\n" in moved and "# Targets" not in moved
    compile(moved, "t", "exec")


def test_g26_the_code_test_problems_get_kinds_not_other():
    from agents.da_problem_kinds import problem_kind

    assert problem_kind("Test C-3 records no evidence") == "evidence"
    assert problem_kind("test_c1_x needs a docstring line 'Targets: <file>'.") == "targets"
    assert problem_kind("The test file has a syntax error on line 3: bad.") == "syntax"


def test_g26_4_failing_requirement_tests_are_said_in_section_2_and_the_pdf(
    settings, request_id, monkeypatch
):
    monkeypatch.setattr(agent, "FAKE_SWITCHES", frozenset({"always_fail"}))

    build(settings, request_id, RecordingFactory())

    report = get_report(settings, request_id, 1)
    code = next(s for s in report["sections"] if s["key"] == "code")
    assert code["rows"] == [] and code["note"] == CODE_TESTS_AFTER_B
    assert CODE_TESTS_AFTER_B.encode() in report_pdf(report)


def test_g26_4_failing_requirement_tests_say_run_only_after_in_section_2():
    failed = LayerBResult(tests=[TestOutcome(name="T.test_t1_ac1_x", result="fail")])

    assert code_tests_missing_text(failed, None, "") == CODE_TESTS_AFTER_B
    assert code_tests_missing_text(failed, None, RERUN_REASON) == CODE_TESTS_AFTER_B
