"""Fix G39 step 7: a person and the fix prompt read what the lock refused, and a memory stop has a
reason (C3 to C6, T7, T11)."""

import json
import threading
from pathlib import Path

import pytest
from werkzeug.serving import make_server

from agents import da_build_flow as flow
from agents import da_build_loop as loop
from agents import da_error_text as words
from agents.da_build_checks import build_failure_report, report_for_generator
from agents.da_load_errors import reason_lines
from agents.da_test_report import build_report
from agents.da_test_report_pdf import _section_rows
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as home_cb
from layouts import da_build_panel as panel
from pydantic_classes.da_build_models import (
    BuildState,
    BuildView,
    FailureReport,
    LayerAResult,
    LayerBResult,
    LoadError,
    ProgressLine,
    RoundRecord,
    TestOutcome,
)
from tests.da_build_play import RecordingFactory, ready_with_workspace
from tests.da_g39_attacks import run, test_text
from tests.da_tree import all_text
from web import da_home_web_server as server_module

LOGS = Path(__file__).resolve().parents[1] / "logs"
REQUEST = "CVDA-2026-0001"
ACTION = "reading a file outside the test folder (secret.txt)"
BLOCKED = f"The test sandbox blocked: {ACTION}"
MEMORY = "Stopped: the tests used more than 2048 MB of memory"
HIDDEN = TestOutcome(name="test_t1_ac1_x", result="fail", message=BLOCKED)
RAISED = TestOutcome(
    name="test_t1_ac1_x", result="error", message=BLOCKED, exception_type="PermissionError"
)


def record(layer_b, **more) -> RoundRecord:
    return RoundRecord(
        request_id=REQUEST, build_number=1, round=1, layer_a=LayerAResult(), layer_b=layer_b, **more
    )


def build_tab(saved: RoundRecord) -> str:
    view = BuildView(
        state=BuildState(request_id=REQUEST, step="b_round_failed"),
        revision=1, request_status="BUILDING", rounds=[saved],
        progress=[ProgressLine(
            request_id=REQUEST, build_number=1, line_number=1, text="Layer B", state="failed")],
    )  # fmt: skip
    return all_text(panel.build_tab(view))


def report_on(layer_b) -> FailureReport:
    return build_failure_report(LayerAResult(), layer_b, [], "", [])


# --- C4 and T7: the line under Layer B ---


def test_t7_the_build_tab_shows_a_refusal_that_the_code_hid():
    layer_b = LayerBResult(tests=[HIDDEN], blocked=[ACTION, "using the network"], strict=True)

    text = build_tab(record(layer_b))

    assert f"Blocked by the test sandbox: {ACTION}" in text
    assert "Blocked by the test sandbox: using the network" in text


def test_t11_a_round_saved_before_g39_opens_as_before():
    saved = json.loads(record(LayerBResult(tests=[HIDDEN]), failure_report=report_on(
        LayerBResult(tests=[HIDDEN]))).model_dump_json())  # fmt: skip
    del saved["layer_b"]["blocked"], saved["failure_report"]["blocked"]

    old = RoundRecord.model_validate_json(json.dumps(saved))

    assert old.layer_b.blocked == [] and old.failure_report.blocked == []
    assert "Blocked by the test sandbox" not in build_tab(old)


# --- C3: the failed test's message ---


def test_c3_the_build_tab_and_the_pdf_say_what_was_blocked():
    layer_b = LayerBResult(tests=[RAISED], blocked=[ACTION], strict=True)
    text = build_tab(record(layer_b, failure_report=report_on(layer_b)))
    pdf = build_report({}, layer_b.tests, layer_b.tests, [], {}, "", False, [], [])

    assert BLOCKED in text and f"{BLOCKED} (raised, not printed)" not in text
    for section in pdf["sections"]:  # the requirement tests and the code tests
        assert f"Message: {BLOCKED}" in _section_rows(section["rows"])


# --- C5: the fix prompt ---


@pytest.mark.parametrize("row", [HIDDEN, RAISED])
def test_c5_the_fix_prompt_says_what_to_do_instead(row):
    text = report_for_generator(report_on(LayerBResult(tests=[row], blocked=[ACTION])))

    assert text.count("Use tempfile for files") == 1 and f"blocked: {ACTION}." in text
    assert "Catch it where the output is printed" not in text  # hiding the refusal is no fix


def test_c5_without_a_refusal_the_prompt_is_as_before():
    row = TestOutcome(name="test_x", result="error", message="bad", exception_type="ValueError")

    text = report_for_generator(report_on(LayerBResult(tests=[row])))

    assert "tempfile" not in text and "Catch it where the output is printed" in text


# --- C6: memory ---

CRASH = "import os; print('MemoryError', flush=True); os._exit(3)"
TWO_MORE = "\n    def test_y(self):\n        pass\n"


def test_c6_a_crash_names_the_test_and_counts_as_the_fault_of_the_code():
    result = run(test_text([CRASH]) + TWO_MORE)

    assert [(t.name, t.result, t.message) for t in result.tests] == [
        ("test_x", "error", MEMORY), ("test_y", "not_run", MEMORY)]  # fmt: skip
    assert not result.ok and result.not_proven == []  # so it uses a round and is not a pause
    assert "\n".join(reason_lines(result)).count(MEMORY) == 1
    text = build_tab(record(result, failure_report=report_on(result)))
    assert MEMORY in text and "raised, not printed" not in text


def test_c6_a_crash_after_much_printing_is_seen_too():
    lots = "print(('x' * 999 + chr(10)) * 400)"

    result = run(test_text([lots, CRASH]))

    assert result.output_cut and [t.message for t in result.tests] == [MEMORY]


def test_c6_a_crash_while_the_file_loads():
    [row] = run(test_text(["pass"], before=CRASH + "\n")).tests[:1]

    assert (row.name, row.result, row.message) == ("(test run)", "error", MEMORY)


def test_c6_another_crash_keeps_its_own_words():
    [row] = run(test_text(["import os; os._exit(3)"])).tests

    assert row.message.startswith("The test run stopped without results.")


def test_c6_an_ordinary_memory_error_says_the_same():
    in_a_test = run(test_text(["bytearray(3 * 1024 ** 3)"]))
    at_import = run(test_text(["pass"], before="bytearray(3 * 1024 ** 3)\n"))

    assert [t.message for t in in_a_test.tests] == [MEMORY]
    assert reason_lines(in_a_test) == [MEMORY]
    assert at_import.load_error == LoadError(
        kind="import", error_type="MemoryError", message=MEMORY,
        traceback_tail=at_import.load_error.traceback_tail,
    )  # fmt: skip
    assert MEMORY in reason_lines(at_import)[0]


# --- in a real browser. Skipped when Playwright or its browser is missing. ---


def test_t7_the_line_in_a_browser(make_live_page, make_settings, published_rulebook, monkeypatch):
    settings = make_settings()
    for module in (home_cb, server_module):
        monkeypatch.setattr(module, "get_settings", lambda: settings)
    real = loop.run_tests

    def blocked_run(*args, **named):
        result = real(*args, **named)
        result.blocked = [ACTION, "using the network"]
        return result

    monkeypatch.setattr(loop, "run_tests", blocked_run)
    request_id = ready_with_workspace(settings)[0]
    flow.start_build(settings, request_id, flow.get_revision(settings, request_id))
    loop.run_build(settings, request_id, RecordingFactory())
    server = make_server("127.0.0.1", 0, server_module.create_app().server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        page = make_live_page("about:blank")
        errors = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.set_viewport_size({"width": 1366, "height": 768})
        page.goto(f"http://127.0.0.1:{server.server_port}/?request={request_id}")
        line = page.get_by_text(f"Blocked by the test sandbox: {ACTION}")
        line.wait_for(timeout=30000)
        line.scroll_into_view_if_needed()
        page.screenshot(path=LOGS / "g39-build-tab-1366.png")
    finally:
        server.shutdown()
    assert errors == []


def test_the_sentences_stand_on_their_own():
    assert words.what_happened("MemoryError", MEMORY) == MEMORY
    assert words.what_happened("PermissionError", BLOCKED) == BLOCKED
    assert words.what_happened("PermissionError", "no") == (
        "PermissionError: no (raised, not printed)")  # fmt: skip
