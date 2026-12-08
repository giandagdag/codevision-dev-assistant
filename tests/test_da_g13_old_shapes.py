"""Fix G13 Z6: saved data from older versions still reads today. These tests only pin that today's
reader copes with each old row; the new G13 reading is tested in the step that adds it (plan)."""

import pytest

from agents.da_understand_rules import open_conflicts
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_escalation import read_open_escalation
from db_table_functions.db_tbl_da_rulebook import get_version
from db_table_functions.db_tbl_da_understand import get_session
from pydantic_classes.da_models import STATUS_ESCALATION
from tests.da_old_shapes import (
    add_approved_libraries_version,
    duplicate_advice_session_request,
    locked_for_nobody_request,
    old_conflict_session_request,
)

pytestmark = pytest.mark.usefixtures("published_rulebook")


def test_an_open_conflict_saved_without_severity_takes_the_rules_severity(make_settings):
    settings = make_settings()
    request_id = old_conflict_session_request(settings)

    session = get_session(settings.db_path, request_id)

    # CV-PY-001 is Should fix in the seed, so (spec: saved data) it is a note, not a block
    assert [c.rule for c in session.rule_conflicts] == ["CV-PY-001"]
    assert session.rule_conflicts[0].severity == "should_fix"
    assert open_conflicts(session) == []


def test_duplicate_advice_items_load_and_are_kept_as_saved(make_settings):
    settings = make_settings()
    request_id = duplicate_advice_session_request(settings)

    session = get_session(settings.db_path, request_id)

    assert len(session.advice_open) == 2  # step 10 merges them when drawn, not in the database


def test_a_rulebook_version_with_approved_libraries_still_loads(make_settings):
    settings = make_settings()
    number = add_approved_libraries_version(settings)

    version = get_version(settings.db_path, number)

    assert version.rulebook.policy.approved_libraries == ["pydantic", "made_up_lib"]


def test_a_request_locked_for_nobody_has_an_open_unassigned_item(make_settings):
    settings = make_settings()
    request_id = locked_for_nobody_request(settings)

    with open_db(settings.db_path) as conn:
        item = read_open_escalation(conn, request_id)
        status = conn.execute(
            "SELECT status FROM da_requests WHERE request_id = ?", (request_id,)
        ).fetchone()["status"]

    assert item.senior_label == "Unassigned"
    assert status == STATUS_ESCALATION
