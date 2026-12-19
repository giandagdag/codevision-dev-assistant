"""Fix G27 step 4b: the "made it worse" line shows on the Tests tab, the report and the PDF."""

from datetime import UTC, datetime

import pytest

from agents import da_build_flow as flow
from agents import da_build_loop as loop
from agents.da_test_report_pdf import report_pdf
from agents.da_test_report_view import get_report
from agents.da_tester_flow import get_tester_view
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_audit import (
    ensure_audit_table,
    insert_audit_event,
    worse_round_line,
)
from layouts.da_tester_panel import tester_report as draw_tests_tab  # not "test*": pytest fixture
from tests.da_build_play import ready_with_workspace

pytestmark = pytest.mark.usefixtures("published_rulebook")
LINE = "Round 3 made it worse (6 of 10 passed). I wrote round 2's code instead (10 of 10 passed)."


@pytest.fixture
def built(make_settings):
    settings = make_settings()
    request_id = ready_with_workspace(settings)[0]
    flow.start_build(settings, request_id, flow.get_revision(settings, request_id))
    loop.run_build(settings, request_id)
    return settings, request_id


def _save_event(settings, request_id, line=LINE):
    details = {"build_number": 1, "round_written": 99, "last_round": 100, "line": line}
    with open_db(settings.db_path) as conn:
        ensure_audit_table(conn)
        insert_audit_event(
            conn, request_id, "system", "best_round_written", details, datetime.now(UTC)
        )


def _texts(node) -> list[str]:
    if isinstance(node, str):
        return [node]
    if isinstance(node, list | tuple):
        return [t for item in node for t in _texts(item)]
    return _texts(getattr(node, "children", None) or [])


def test_g27_no_event_means_no_line_anywhere(built):
    settings, request_id = built
    with open_db(settings.db_path) as conn:
        assert worse_round_line(conn, request_id, 1) == ""
    assert get_tester_view(settings, request_id).worse_line == ""
    assert not get_report(settings, request_id, 1)["header"].get("worse_line")


def test_g27_the_line_comes_from_the_saved_event(built):
    settings, request_id = built
    _save_event(settings, request_id)
    with open_db(settings.db_path) as conn:
        assert worse_round_line(conn, request_id, 1) == LINE
    view = get_tester_view(settings, request_id)
    assert view.worse_line == LINE
    assert LINE in _texts(draw_tests_tab(view, can_act=False))
    report = get_report(settings, request_id, 1)
    assert report["header"]["worse_line"] == LINE
    assert report_pdf(report).startswith(b"%PDF-")  # the line is one more paragraph, no new failure
