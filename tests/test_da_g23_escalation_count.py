"""Fix G23 E1/E2 (G23-11): a build that stopped before any test ran does not count toward
escalation. Gian's answer on #165 (Option A): a test file that failed to load, of any type, is such
a build; sandbox errors stay counted (parked G23-a)."""

import pytest

from agents import da_build_agent as agent
from agents import da_build_flow as flow
from agents import da_build_loop as loop
from agents.da_error_text import NOT_COUNTED_LINE, all_could_not_test
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_build import ensure_build_tables
from db_table_functions.db_tbl_da_refine import read_tested
from pydantic_classes.da_build_models import LayerBResult, LoadError, TestOutcome
from tests.da_build_play import chat, ready_with_workspace, request_status

pytestmark = pytest.mark.usefixtures("published_rulebook")


def _layer(tests=(), load_error=None):
    return LayerBResult(tests=list(tests), load_error=load_error)


def _test(result, exception_type=""):
    return TestOutcome(name="t", result=result, exception_type=exception_type)


def in_a_row(settings, request_id) -> int:
    with open_db(settings.db_path) as conn:
        ensure_build_tables(conn)
        return read_tested(conn, request_id)["not_passing_in_a_row"]


def test_all_could_not_test_reads_the_exit_case_and_any_load_error():
    assert all_could_not_test(_layer([_test("error", "SystemExit")]))
    assert all_could_not_test(_layer(load_error=LoadError(error_type="SystemExit")))
    assert all_could_not_test(_layer(load_error=LoadError(kind="import", error_type="ImportError")))


def test_a_real_failure_a_mixed_run_or_no_result_is_not_could_not_test():
    assert not all_could_not_test(_layer([_test("fail", "AssertionError")]))
    assert not all_could_not_test(_layer([_test("error", "SystemExit"), _test("fail", "KeyError")]))
    assert not all_could_not_test(_layer([_test("pass")]))
    assert not all_could_not_test(None)


def test_a_tear_down_stand_in_after_tests_that_really_ran_still_counts():
    after_tests = _layer([_test("fail", "AssertionError")], LoadError(kind="set_up"))

    assert not all_could_not_test(after_tests)


def test_g23_11_a_build_that_stopped_at_load_time_is_not_counted(make_settings, monkeypatch):
    settings = make_settings()
    request_id = ready_with_workspace(settings)[0]
    real = loop.run_tests

    def runner(*args, **kwargs):  # the real shape: the test file raised SystemExit while loading
        result = real(*args, **kwargs)
        result.tests = [t.model_copy(update={"result": "not_run"}) for t in result.tests]
        tail = ['  File "/tmp/da_sandbox_x/src/agents/excel_processor.py", line 3', "SystemExit: 2"]
        result.load_error = LoadError(kind="other", error_type="SystemExit", traceback_tail=tail)
        return result

    monkeypatch.setattr(loop, "run_tests", runner)
    flow.start_build(settings, request_id, flow.get_revision(settings, request_id))

    assert loop.run_build(settings, request_id) == "done"

    assert request_status(settings, request_id) == "NOT_PASSING"
    assert in_a_row(settings, request_id) == 0
    assert chat(settings, request_id, "assistant")[-1] == NOT_COUNTED_LINE


def test_e2_a_build_whose_tests_ran_and_failed_still_counts(make_settings, monkeypatch):
    settings = make_settings()
    request_id = ready_with_workspace(settings)[0]
    monkeypatch.setattr(agent, "FAKE_SWITCHES", frozenset({"always_fail"}))
    flow.start_build(settings, request_id, flow.get_revision(settings, request_id))

    assert loop.run_build(settings, request_id) == "done"

    assert in_a_row(settings, request_id) == 1
    assert NOT_COUNTED_LINE not in chat(settings, request_id, "assistant")
