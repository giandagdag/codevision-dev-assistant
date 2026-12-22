"""G15 review round 2: the P2 line is about the files last tested, not any older check run."""

from datetime import UTC, datetime

import pytest

from agents import da_refine_actions as actions
from agents import da_refine_flow as rflow
from agents import da_refine_lanes as lanes
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_build import read_build_state
from db_table_functions.db_tbl_da_refine import set_last_tested
from tests.da_old_shapes import passing_check_with_a_must_fix

NOW = datetime(2026, 11, 14, 9, 0, tzinfo=UTC)
pytestmark = pytest.mark.usefixtures("published_rulebook")


def test_after_a_restore_the_bar_no_longer_says_your_edits_pass(make_settings, monkeypatch):
    settings = make_settings()
    request_id, _ = passing_check_with_a_must_fix(settings, monkeypatch)
    with open_db(settings.db_path) as conn:
        current = read_build_state(conn, request_id).build_number
        set_last_tested(conn, request_id, current + 1, "restore", NOW)

    box = actions.get_refine_bar(settings, request_id)

    assert "Your edits pass all tests" not in box.note


def test_undo_does_not_ask_the_restore_question(make_settings, monkeypatch):
    settings = make_settings()
    request_id, _ = passing_check_with_a_must_fix(settings, monkeypatch)
    actions.perform_refine(
        settings, rflow.RESTORE_KEY, request_id, lanes.get_refine_revision(settings, request_id)
    )
    box = actions.get_refine_bar(settings, request_id)
    keys = [key for key, _ in box.buttons]

    assert "did not pass. Your edits passed all" not in box.note
    assert "restore_cancel" in keys
