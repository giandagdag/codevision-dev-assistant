"""G13 step 12 (K3, K4): a package that is not installed is asked of an Admin, who answers
"Installed, check again" or "Not allowed". No Admin at all: nothing is sent and nothing locks."""

from datetime import UTC, datetime

import pytest

from agents import da_escalation_routing as routing
from agents import da_package_actions as actions
from agents.da_inbox import inbox_rows
from agents.da_question_popup import ASK_SENIOR, _conflict_question, install_label
from agents.da_senior_actions import SeniorActionError
from agents.da_understand_flow import _turn, open_install
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_escalation import read_open_escalation
from db_table_functions.db_tbl_da_requests import read_request
from db_table_functions.db_tbl_da_understand import read_messages, read_session
from pydantic_classes.da_request_record_models import UnderstandSession
from pydantic_classes.da_rule_conflict_models import RuleConflict
from tests.da_old_shapes import confirmed_id

pytestmark = pytest.mark.usefixtures("published_rulebook")
NOW = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)
NOT_INSTALLED = RuleConflict(
    "AC-1", "LIB:email_validator", "'email_validator' is not installed on the server.", ""
)
BLOCKED = RuleConflict("AC-1", "LIB:subprocess", "'subprocess' is a blocked import.", "")


def _options(conflict):
    record = {"request_id": "CVDA-2026-0001", "rulebook_version": 1}
    session = UnderstandSession(request_id="CVDA-2026-0001", record=record)
    return [o.label for o in _conflict_question(conflict, session).options]


def test_not_installed_package_offers_ask_to_install_not_ask_a_senior():  # G13-17
    labels = _options(NOT_INSTALLED)
    assert install_label(NOT_INSTALLED) == "Ask to install email_validator on the server"
    assert install_label(NOT_INSTALLED) in labels and ASK_SENIOR not in labels


def test_blocked_import_keeps_ask_a_senior():  # G13-19
    labels = _options(BLOCKED)
    assert ASK_SENIOR in labels and not any(x.startswith("Ask to install") for x in labels)


def _ask(settings, request_id):
    with open_db(settings.db_path) as conn:
        revision = read_session(conn, request_id).revision
    with _turn(settings.db_path, request_id, revision, NOW) as turn:
        open_install(turn, NOT_INSTALLED, "The report needs to check e-mail addresses.")


def _chat(settings, request_id) -> str:
    with open_db(settings.db_path) as conn:
        return " ".join(m.text for m in read_messages(conn, request_id))


def _open(settings, request_id):
    with open_db(settings.db_path) as conn:
        return read_open_escalation(conn, request_id)


def test_ask_to_install_makes_one_admin_item_and_locks(make_settings):  # G13-17
    settings = make_settings(admin_source="home", admin_ids=("boss-01",))
    routing.configure_admins(settings)
    request_id = confirmed_id(settings)

    _ask(settings, request_id)

    row = _open(settings, request_id)
    assert row.triggers == ["package_install"] and row.senior_label == "Admin"
    assert row.package_asks[0].rule == "LIB:email_validator"
    assert [r.has_package_ask for r in inbox_rows(settings, "boss-01")] == [True]
    assert inbox_rows(settings, "dev-home-01") == []
    with open_db(settings.db_path) as conn:
        assert read_request(conn, request_id).status == "ESCALATION_REQUIRED"


def test_no_admin_sends_nothing_and_says_so(make_settings):
    settings = make_settings(admin_source="home", admin_ids=())
    routing.configure_admins(settings)
    request_id = confirmed_id(settings)

    _ask(settings, request_id)

    assert _open(settings, request_id) is None
    assert "No Admin is known" in _chat(settings, request_id)


def test_installed_check_again_still_missing_keeps_the_row_open(make_settings):  # G13-17
    settings = make_settings(admin_source="home", admin_ids=("boss-01",))
    routing.configure_admins(settings)
    request_id = confirmed_id(settings)
    _ask(settings, request_id)
    row = _open(settings, request_id)

    with pytest.raises(SeniorActionError, match="Still not installed: email_validator"):
        actions.installed_check_again(settings, row.escalation_id, row.revision, "boss-01", "done")

    assert _open(settings, request_id) is not None


def test_installed_check_again_closes_the_item(make_settings, monkeypatch):  # G13-17
    settings = make_settings(admin_source="home", admin_ids=("boss-01",))
    routing.configure_admins(settings)
    request_id = confirmed_id(settings)
    _ask(settings, request_id)
    row = _open(settings, request_id)
    with open_db(settings.db_path) as conn:
        revision = read_session(conn, request_id).revision
    with _turn(settings.db_path, request_id, revision, NOW) as turn:
        turn.session.rule_check_for = "old-check"  # the check that named the package as missing
    monkeypatch.setattr(actions, "check_again", lambda _settings: None)
    monkeypatch.setattr(actions, "allowed", lambda _name, _policy: True)

    actions.installed_check_again(settings, row.escalation_id, row.revision, "boss-01", "done")

    assert _open(settings, request_id) is None
    with open_db(settings.db_path) as conn:
        assert read_request(conn, request_id).status != "ESCALATION_REQUIRED"
        assert read_session(conn, request_id).step == "checkpoint"
        assert read_session(conn, request_id).rule_check_for == ""  # Proceed re-checks
        events = [r[0] for r in conn.execute("SELECT event_type FROM da_audit_events")]
    assert "package_install_asked" in events and "package_install_done" in events


def test_not_allowed_returns_the_request_with_the_reason(make_settings):  # G13-17
    settings = make_settings(admin_source="home", admin_ids=("boss-01",))
    routing.configure_admins(settings)
    request_id = confirmed_id(settings)
    _ask(settings, request_id)
    row = _open(settings, request_id)

    actions.package_not_allowed(
        settings, row.escalation_id, row.revision, "boss-01", "Bank policy forbids it."
    )

    assert _open(settings, request_id) is None
    assert "Not allowed on the server (email_validator): Bank policy forbids it." in _chat(
        settings, request_id
    )
    with open_db(settings.db_path) as conn:
        events = [r[0] for r in conn.execute("SELECT event_type FROM da_audit_events")]
    assert "package_install_refused" in events
