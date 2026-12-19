"""Fix G27 old data: a Must fix saved before G27 on a rule now at FYI stays as saved."""

from datetime import UTC, datetime

import pytest

from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_build import ensure_build_tables
from db_table_functions.db_tbl_da_tester import insert_review, read_reviews
from pydantic_classes.da_tester_models import Finding, ReviewRecord
from tests.da_build_play import ready_with_workspace

pytestmark = pytest.mark.usefixtures("published_rulebook")
NOW = datetime(2026, 12, 1, tzinfo=UTC)


def test_g27_a_pre_g27_must_fix_on_a_fyi_rule_is_read_back_as_saved(make_settings):
    settings = make_settings()
    request_id = ready_with_workspace(settings)[0]
    old = Finding(
        finding_id="F-1", check=5, severity="must_fix", file="src/a.py", line=3,
        quote="x = 1", cites="CV-PY-001", message="Old finding.",
    )  # fmt: skip
    review = ReviewRecord(
        request_id=request_id, build_number=1, round=1, review_number=1, findings=[old]
    )
    with open_db(settings.db_path) as conn:
        ensure_build_tables(conn)
        insert_review(conn, review, NOW)
        saved = read_reviews(conn, request_id, 1)
    assert [(f.cites, f.severity) for f in saved[0].findings] == [("CV-PY-001", "must_fix")]
