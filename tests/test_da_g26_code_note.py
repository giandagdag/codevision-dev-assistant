"""Fix G26 step 2: the plain reason no code tests exist is saved with the round."""

from datetime import UTC, datetime

import pytest

from agents.da_code_tests import CODE_TESTS_AFTER_B, code_tests_reason
from agents.da_test_report import report_summary_line
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_build import ensure_build_tables, insert_round, read_rounds
from db_table_functions.db_tbl_da_requests import create_request
from pydantic_classes.da_build_models import LayerAResult, LayerBResult, RoundRecord, TestOutcome

NOW = datetime(2026, 12, 1, tzinfo=UTC)


@pytest.fixture
def request_id(db_path, published_rulebook):
    return create_request(db_path, "New change request", "dev-0001", now=NOW).request_id


def _round(request_id, number, note=""):
    return RoundRecord(
        request_id=request_id,
        build_number=1,
        round=number,
        layer_a=LayerAResult(),
        code_tests_note=note,
    )


def test_g26_the_reason_round_trips_and_a_plain_round_reads_empty(db_path, request_id):
    with open_db(db_path) as conn:
        ensure_build_tables(conn)
        insert_round(conn, _round(request_id, 1, CODE_TESTS_AFTER_B), NOW)
        insert_round(conn, _round(request_id, 2), NOW)
        rounds = read_rounds(conn, request_id, 1)
    assert [r.code_tests_note for r in rounds] == [CODE_TESTS_AFTER_B, ""]


def test_g26_a_table_made_before_g26_gets_the_column_and_old_rows_read_empty(db_path, request_id):
    with open_db(db_path) as conn:
        ensure_build_tables(conn)
        insert_round(conn, _round(request_id, 1), NOW)
        conn.execute("ALTER TABLE da_build_rounds DROP COLUMN code_tests_note")
    with open_db(db_path) as conn:
        ensure_build_tables(conn)
        assert read_rounds(conn, request_id, 1)[0].code_tests_note == ""


def _passed_b():
    return LayerBResult(tests=[TestOutcome(name="T.test_t1_ac1_x", result="pass")])


def _failed_b():
    return LayerBResult(tests=[TestOutcome(name="T.test_t1_ac1_x", result="fail")])


def test_g26_3_the_summary_line_says_why_there_are_no_code_tests(request_id):
    def line(layer_b, note):
        item = _round(request_id, 1, note).model_copy(update={"layer_b": layer_b})
        return report_summary_line([item])

    assert "Against the code: no tests. Code tests run only after" in line(_failed_b(), "")
    both = line(_passed_b(), "The Tester's reply held no usable code tests.")
    assert "no usable code tests. The build stands on the requirement tests." in both
    assert "Reason not recorded: build before G26." in line(_passed_b(), "")


def test_g26_the_reason_is_plain_words_from_the_apps_own_problems():
    assert "no usable code tests" in code_tests_reason([])
    text = code_tests_reason(["The test file has no test method.", "Other."])
    assert "no test method" in text and "1 more" in text
    assert "could not be reached" in code_tests_reason(["x"], "AI is down")
