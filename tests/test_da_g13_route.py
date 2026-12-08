"""G13 step 9c (Q5): an escalation never goes to nobody. No senior and no backup: every Admin;
no Admin either: nothing is sent, nothing is locked, and the chat says what to do."""

from datetime import UTC, datetime

import pytest

from agents import da_escalation_routing as routing
from agents.da_escalation_flow import escalate, request_triggers
from agents.da_escalation_triggers import get_help
from agents.da_inbox import matches_me
from agents.da_senior_actions import get_chat_lock
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_audit import ensure_audit_table
from db_table_functions.db_tbl_da_build import ensure_build_tables
from db_table_functions.db_tbl_da_escalation import read_open_escalation
from db_table_functions.db_tbl_da_requests import create_request, read_request
from db_table_functions.db_tbl_da_understand import read_messages
from pydantic_classes.da_escalation_models import ADMIN_LABEL, EscalationRow
from tests.da_old_shapes import locked_for_nobody_request

pytestmark = pytest.mark.usefixtures("published_rulebook")
NOW = datetime(2026, 11, 14, 9, 0, tzinfo=UTC)
NOBODY_WORDS = "Nobody can answer this yet: name a senior for"


@pytest.fixture
def request_id(db_path):
    created = create_request(db_path, "Add a limit check", "dev-home-01", NOW).request_id
    with open_db(db_path) as conn:
        ensure_build_tables(conn)
        ensure_audit_table(conn)
    return created


def _help(db_path, request_id):
    with open_db(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        decision = get_help(request_triggers(conn, request_id), "Understand", "test")
        return escalate(conn, request_id, decision, NOW, "Escalated in Understand: test")


def _chat(db_path, request_id) -> str:
    with open_db(db_path) as conn:
        return " ".join(m.text for m in read_messages(conn, request_id))


def test_no_senior_goes_to_every_admin(make_settings, request_id):  # G13-13
    settings = make_settings(admin_source="home", admin_ids=("boss-01",))
    routing.configure_admins(settings)

    result = _help(settings.db_path, request_id)

    assert result.opened and result.row.senior_label == ADMIN_LABEL
    assert "Admin users" in _chat(settings.db_path, request_id)
    assert matches_me(result.row, "boss-01") and not matches_me(result.row, "dev-home-01")


def test_nobody_at_all_sends_nothing_and_locks_nothing(make_settings, request_id):  # G13-13
    settings = make_settings(admin_source="home", admin_ids=())
    routing.configure_admins(settings)

    result = _help(settings.db_path, request_id)

    assert not result.opened
    with open_db(settings.db_path) as conn:
        assert read_open_escalation(conn, request_id) is None
        assert read_request(conn, request_id).status != "ESCALATION_REQUIRED"
    assert NOBODY_WORDS in _chat(settings.db_path, request_id)


def test_work_setting_reads_the_same_admin_list(make_settings, request_id):
    settings = make_settings(admin_source="codevision", admin_ids=("boss-01",))
    routing.configure_admins(settings)  # Gian, #134: DA_ADMIN_IDS at work too, for now

    assert _help(settings.db_path, request_id).opened


def test_a_request_locked_for_nobody_unlocks_when_opened(make_settings):  # G13-14
    settings = make_settings(admin_source="home", admin_ids=())
    request_id = locked_for_nobody_request(settings)
    routing.configure_admins(settings)

    lock = get_chat_lock(settings, request_id)

    assert not lock.locked
    with open_db(settings.db_path) as conn:
        assert read_open_escalation(conn, request_id) is None
        assert read_request(conn, request_id).status != "ESCALATION_REQUIRED"
    assert NOBODY_WORDS in _chat(settings.db_path, request_id)


def test_the_same_old_request_stays_locked_when_an_admin_exists(make_settings):
    settings = make_settings(admin_source="home", admin_ids=("boss-01",))
    request_id = locked_for_nobody_request(settings)
    routing.configure_admins(settings)

    assert get_chat_lock(settings, request_id).locked
    assert isinstance(_row(settings, request_id), EscalationRow)


def _row(settings, request_id):
    with open_db(settings.db_path) as conn:
        return read_open_escalation(conn, request_id)
