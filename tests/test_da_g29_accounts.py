import json
import logging
from datetime import UTC, datetime, timedelta

import pytest
from werkzeug.security import check_password_hash

from agents import da_accounts as acc
from agents.da_admin_audit import read_admin_events
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_accounts import get_account

NOW = datetime(2026, 12, 21, 3, 0, tzinfo=UTC)
GOOD = "correct horse battery"


@pytest.fixture(autouse=True)
def audit_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path / "index"))


def ask(settings, lan_id="DEV001", email="d1@uobgroup.com", password=GOOD, code="", name="Dee One"):
    return acc.request_account(settings, lan_id, name, email, password, password, code, NOW)


def row(settings, lan_id):
    with open_db(settings.db_path) as conn:
        return dict(get_account(conn, lan_id))


def test_g29_2_each_field_shows_its_message_and_nothing_is_saved(make_settings, db_path):
    settings = make_settings()
    result = acc.request_account(settings, "GDAG1", "Gian", "x@gmail.com", "a" * 11, "a" * 11)

    assert not result.ok
    assert set(result.errors) == {"lan_id", "email", "password"}
    assert not db_path.exists() or get_row_count(settings) == 0


def get_row_count(settings):
    with open_db(settings.db_path) as conn:
        from db_table_functions.db_tbl_da_accounts import list_accounts

        return len(list_accounts(conn))


def test_g29_3_valid_request_is_pending_and_audited_with_no_password(make_settings, caplog):
    settings = make_settings()
    with caplog.at_level(logging.DEBUG):
        result = ask(settings, lan_id="dev001")

    assert result.ok and result.status == "pending"
    saved = row(settings, "DEV001")
    assert saved["status"] == "pending" and saved["email"] == "d1@uobgroup.com"
    assert saved["password_hash"] != GOOD and check_password_hash(saved["password_hash"], GOOD)
    events = read_admin_events()
    assert [e["kind"] for e in events] == ["account_requested"]
    assert events[0]["lan_id"] == "DEV001"
    # D5: no password text in the database file, the audit file or the log.
    assert GOOD.encode() not in settings.db_path.read_bytes()
    assert GOOD not in json.dumps(events) and GOOD not in caplog.text


def test_duplicates_are_refused_and_rejected_may_ask_again(make_settings):
    settings = make_settings()
    ask(settings)

    assert ask(settings).errors["lan_id"] == "This LAN ID already has an account."
    other = ask(settings, lan_id="DEV002")
    assert other.errors["email"] == "This email already has an account."
    acc.reject(settings, "DEV001", "ADM001", "not known")
    again = ask(settings, name="Dee Again")
    assert again.ok and row(settings, "DEV001")["status"] == "pending"
    assert row(settings, "DEV001")["full_name"] == "Dee Again"


def test_disabled_lan_id_cannot_ask_again(make_settings):
    settings = make_settings()
    ask(settings)
    acc.approve(settings, "DEV001", "ADM001")
    acc.disable(settings, "DEV001", "ADM001")

    assert ask(settings).errors["lan_id"] == "This LAN ID already has an account. Ask an Admin."


def test_g29_4_pending_rejected_disabled_messages(make_settings):
    settings = make_settings()
    ask(settings)
    assert acc.check_sign_in(settings, "dev001", GOOD, NOW).kind == "pending"
    acc.reject(settings, "DEV001", "ADM001", "unknown person")
    rejected = acc.check_sign_in(settings, "DEV001", GOOD, NOW)
    assert rejected.kind == "rejected" and "unknown person" in rejected.message
    assert "send a new request" in rejected.message
    ask(settings)
    acc.approve(settings, "DEV001", "ADM001")
    acc.disable(settings, "DEV001", "ADM001")
    assert acc.check_sign_in(settings, "DEV001", GOOD, NOW).kind == "disabled"


def test_g29_5_first_click_wins(make_settings):
    settings = make_settings()
    ask(settings)

    assert acc.approve(settings, "DEV001", "ADM001", "Admin A").ok
    second = acc.approve(settings, "DEV001", "ADM002", "Admin B")
    assert not second.ok and second.message == "Already approved by Admin A."
    assert not acc.reject(settings, "DEV001", "ADM002", "late").ok
    assert row(settings, "DEV001")["status"] == "active"


def test_g29_6_five_wrong_tries_lock_for_15_minutes_and_unlock_opens(make_settings):
    settings = make_settings()
    ask(settings)
    acc.approve(settings, "DEV001", "ADM001")

    for left in (4, 3, 2, 1):
        wrong = acc.check_sign_in(settings, "DEV001", "bad-password-1", NOW)
        assert wrong.kind == "wrong" and f"{left} tries left" in wrong.message
    assert acc.check_sign_in(settings, "DEV001", "bad-password-1", NOW).kind == "locked"
    assert acc.check_sign_in(settings, "DEV001", GOOD, NOW + timedelta(minutes=14)).kind == "locked"
    assert acc.check_sign_in(settings, "DEV001", GOOD, NOW + timedelta(minutes=16)).ok
    assert "account_locked" in [e["kind"] for e in read_admin_events()]
    # Unlock on the Users tab opens it at once.
    for _ in range(5):
        acc.check_sign_in(settings, "DEV001", "bad-password-1", NOW)
    assert acc.unlock(settings, "DEV001", "ADM001").ok
    assert acc.check_sign_in(settings, "DEV001", GOOD, NOW).ok


def test_unknown_lan_id_gets_the_same_kind_of_message(make_settings):
    settings = make_settings()
    ask(settings)
    acc.approve(settings, "DEV001", "ADM001")

    unknown = acc.check_sign_in(settings, "NOBODY", "whatever-password", NOW)
    known = acc.check_sign_in(settings, "DEV001", "whatever-password", NOW)

    assert unknown.kind == known.kind == "wrong"
    assert "LAN ID or password is not right" in unknown.message
    assert not unknown.ok


def test_g29_7_setup_code_right_wrong_and_empty(make_settings, monkeypatch):
    admins = make_settings(admin_setup_code="open-sesame")
    (admins.db_path.parent / "da_admins.json").write_text(
        json.dumps([{"lan_id": "ADM001", "name": "Ann Admin"}]), encoding="utf-8"
    )
    right = ask(admins, lan_id="ADM001", email="a@uobgroup.com", code="open-sesame")
    assert right.status == "active"
    assert row(admins, "ADM001")["decided_by"] == "setup code"
    wrong = ask(admins, lan_id="ADM001", email="b@uobgroup.com", code="nope")
    assert not wrong.ok  # same LAN ID is taken; check a fresh Admin with a wrong code below
    (admins.db_path.parent / "da_admins.json").write_text(
        json.dumps([{"lan_id": "ADM002", "name": "Bo Admin"}]), encoding="utf-8"
    )
    assert ask(admins, lan_id="ADM002", email="c@uobgroup.com", code="nope").status == "pending"
    # A code from someone who is not on the Admin list never makes an Admin account.
    stranger = ask(admins, lan_id="DEV009", email="e@uobgroup.com", code="open-sesame")
    assert stranger.status == "pending"
    off = make_settings(admin_setup_code="")  # empty code in .env: self-sign-up is off
    (off.db_path.parent / "da_admins.json").write_text(
        json.dumps([{"lan_id": "ADM003", "name": "Cy Admin"}]), encoding="utf-8"
    )
    assert ask(off, lan_id="ADM003", email="d@uobgroup.com", code="").status == "pending"
    assert "open-sesame" not in json.dumps(read_admin_events())


def test_g29_8_reset_shows_the_password_once_and_bumps_session_version(make_settings):
    settings = make_settings()
    ask(settings)
    acc.approve(settings, "DEV001", "ADM001")
    version = row(settings, "DEV001")["session_version"]

    result = acc.reset_password(settings, "DEV001", "ADM001")

    assert result.ok and len(result.temp_password) == 16
    saved = row(settings, "DEV001")
    assert saved["must_change_password"] == 1 and saved["session_version"] == version + 1
    assert result.temp_password.encode() not in settings.db_path.read_bytes()
    assert result.temp_password not in json.dumps(read_admin_events())
    signed = acc.check_sign_in(settings, "DEV001", result.temp_password, NOW)
    assert signed.ok and signed.must_change_password


def test_change_password_rules_and_audit(make_settings):
    settings = make_settings()
    ask(settings)
    acc.approve(settings, "DEV001", "ADM001")

    assert not acc.change_password(settings, "DEV001", GOOD, "short", "short").ok
    assert not acc.change_password(settings, "DEV001", GOOD, "a" * 12, "b" * 12).ok
    assert not acc.change_password(settings, "DEV001", "wrong-current", "n" * 12, "n" * 12).ok
    assert not acc.change_password(settings, "DEV001", GOOD, GOOD, GOOD).ok
    assert acc.change_password(settings, "DEV001", GOOD, "new-password-123", "new-password-123").ok
    assert row(settings, "DEV001")["session_version"] == 2
    assert "password_changed" in [e["kind"] for e in read_admin_events()]


def test_an_admin_cannot_disable_themself_and_reject_needs_a_reason(make_settings):
    settings = make_settings()
    ask(settings)
    acc.approve(settings, "DEV001", "ADM001")

    assert not acc.disable(settings, "dev001", "DEV001").ok
    ask(settings, lan_id="DEV002", email="d2@uobgroup.com")
    assert not acc.reject(settings, "DEV002", "ADM001", "  ").ok
    assert not acc.reject(settings, "DEV002", "ADM001", "x" * 201).ok


def test_the_table_is_made_on_an_old_database(make_settings):
    settings = make_settings()
    with open_db(settings.db_path) as conn:  # an old database: no da_accounts yet
        conn.execute("CREATE TABLE other (x)")

    assert ask(settings).ok
