"""Fix G27 step 4a: after a budget-end close kept round 2, round 2 shows as the last round."""

import sqlite3
from datetime import UTC, datetime

import pytest

from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_audit import (
    ensure_audit_table,
    insert_audit_event,
    written_round_limit,
)
from db_table_functions.db_tbl_da_build import ensure_build_tables, insert_round, read_rounds
from db_table_functions.db_tbl_da_requests import create_request
from db_table_functions.db_tbl_da_tester import insert_review, read_reviews
from pydantic_classes.da_build_models import LayerAResult, RoundRecord
from pydantic_classes.da_tester_models import ReviewRecord

NOW = datetime(2026, 12, 1, tzinfo=UTC)


@pytest.fixture
def request_id(db_path, published_rulebook):
    return create_request(db_path, "New change request", "dev-0001", now=NOW).request_id


def _fill(conn, request_id, build=1):
    for number in (1, 2, 3):
        key = {"request_id": request_id, "build_number": build, "round": number}
        insert_round(conn, RoundRecord(**key, layer_a=LayerAResult()), NOW)
        insert_review(conn, ReviewRecord(**key, review_number=number), NOW)


def _event(conn, request_id, build=1, written=2, last=3):
    insert_audit_event(
        conn,
        request_id,
        "system",
        "best_round_written",
        {"build_number": build, "round_written": written, "last_round": last},
        NOW,
    )


def test_g27_without_the_event_the_last_round_is_still_last(db_path, request_id):
    with open_db(db_path) as conn:
        ensure_build_tables(conn)
        ensure_audit_table(conn)
        _fill(conn, request_id)
        assert [r.round for r in read_rounds(conn, request_id, 1)] == [1, 2, 3]
        assert [r.round for r in read_reviews(conn, request_id, 1)] == [1, 2, 3]
        assert written_round_limit(conn, request_id, 1) is None


def test_g27_with_the_event_round_3_is_hidden_for_that_build_only(db_path, request_id):
    with open_db(db_path) as conn:
        ensure_build_tables(conn)
        ensure_audit_table(conn)
        _fill(conn, request_id, build=1)
        _fill(conn, request_id, build=2)
        _event(conn, request_id, build=1)
        assert written_round_limit(conn, request_id, 1) == 2
        assert written_round_limit(conn, request_id, 2) is None
        assert [r.round for r in read_rounds(conn, request_id, 1)] == [1, 2]
        assert [r.round for r in read_reviews(conn, request_id, 1)] == [1, 2]
        assert [r.round for r in read_rounds(conn, request_id, 2)] == [1, 2, 3]


def test_g27_a_database_with_no_audit_table_is_unchanged(db_path, request_id):
    with open_db(db_path) as conn:
        ensure_build_tables(conn)
        _fill(conn, request_id)
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("SELECT 1 FROM da_audit_events")
        assert written_round_limit(conn, request_id, 1) is None
        assert [r.round for r in read_rounds(conn, request_id, 1)] == [1, 2, 3]
