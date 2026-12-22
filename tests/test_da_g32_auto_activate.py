"""G32 Part 4: a pending account on the Admin list turns active at its next correct sign-in."""

import json

import pytest

from agents import da_accounts as acc
from agents.da_account_cards import account_cards
from agents.da_admin_audit import read_admin_events
from agents.da_users_list import user_rows
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_accounts import get_account
from layouts import da_inbox_accounts

GOOD = "correct horse battery"


@pytest.fixture
def settings(make_settings, monkeypatch, tmp_path):
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path / "index"))
    return make_settings(admin_setup_code="open-sesame")  # no Admin list file yet


def list_admins(settings, *lan_ids):
    """Write da_admins.json with these LAN IDs."""
    people = [{"lan_id": lan_id, "name": "Ann Admin"} for lan_id in lan_ids]
    (settings.db_path.parent / "da_admins.json").write_text(json.dumps(people), encoding="utf-8")


def ask(settings, lan_id, setup_code=""):
    acc.request_account(settings, lan_id, "Some One", f"{lan_id.lower()}@uobgroup.com", GOOD, GOOD,
                        setup_code)


def status_of(settings, lan_id):
    with open_db(settings.db_path) as conn:
        return get_account(conn, lan_id)["status"]


def test_g32_5_pending_admin_list_account_turns_active_with_audit_and_closed_card(settings):
    ask(settings, "ADM001")
    assert status_of(settings, "ADM001") == "pending"
    list_admins(settings, "ADM001")  # the file is made after the request: the work case

    result = acc.check_sign_in(settings, "ADM001", GOOD)

    assert result.ok and result.lan_id == "ADM001"
    assert status_of(settings, "ADM001") == "active"
    assert any(e["kind"] == "account_auto_activated" for e in read_admin_events())
    cards = account_cards(settings)
    assert [c.state for c in cards if c.lan_id == "ADM001"] == ["approved"]
    text = str(da_inbox_accounts.account_section(cards))
    assert "Turned active at sign-in: on the Admin list." in text
    assert [r.status for r in user_rows(settings, "ADM001") if r.lan_id == "ADM001"] == ["active"]


def test_g32_6_wrong_password_not_on_list_rejected_and_disabled_change_nothing(settings):
    for lan_id in ("ADM001", "DEV001", "ADM002", "ADM003"):
        ask(settings, lan_id)
    list_admins(settings, "ADM001", "ADM002", "ADM003")
    wrong = acc.check_sign_in(settings, "ADM001", "not the password!")
    assert not wrong.ok and wrong.kind == "wrong"
    assert status_of(settings, "ADM001") == "pending"

    assert acc.check_sign_in(settings, "DEV001", GOOD).kind == "pending"
    assert status_of(settings, "DEV001") == "pending"

    acc.reject(settings, "ADM002", "ADM009", "No")
    assert acc.check_sign_in(settings, "ADM002", GOOD).kind == "rejected"
    acc.approve(settings, "ADM003", "ADM009")
    acc.disable(settings, "ADM003", "ADM009")
    assert acc.check_sign_in(settings, "ADM003", GOOD).kind == "disabled"
    assert status_of(settings, "ADM002") == "rejected"
    assert status_of(settings, "ADM003") == "disabled"
    assert not any(e["kind"] == "account_auto_activated" for e in read_admin_events())


@pytest.mark.parametrize("setup_code", ["", "wrong"])
def test_f1_a_lan_id_already_listed_when_it_asks_waits_for_an_admin(settings, setup_code):
    """#214 option A: the setup code cannot be skipped once the LAN ID is on the list."""
    list_admins(settings, "ADM001")
    ask(settings, "ADM001", setup_code)

    assert acc.check_sign_in(settings, "ADM001", GOOD).kind == "pending"
    assert status_of(settings, "ADM001") == "pending"
    assert not any(e["kind"] == "account_auto_activated" for e in read_admin_events())
    [card] = account_cards(settings)
    assert card.state == "pending"  # the Inbox card still waits, with its buttons

    assert acc.approve(settings, "ADM001", "ADM009").ok
    assert acc.check_sign_in(settings, "ADM001", GOOD).ok


def test_f1_a_rejected_lan_id_that_asks_again_once_listed_waits_for_an_admin(settings):
    ask(settings, "ADM001")
    acc.reject(settings, "ADM001", "ADM009", "Who is this?")
    list_admins(settings, "ADM001")
    ask(settings, "ADM001")

    assert acc.check_sign_in(settings, "ADM001", GOOD).kind == "pending"


def test_f1_a_request_made_while_the_list_file_is_broken_waits_for_an_admin(settings):
    """Nobody can tell then if the LAN ID was listed, so it does not count as not listed."""
    (settings.db_path.parent / "da_admins.json").write_text("not json", encoding="utf-8")
    ask(settings, "ADM001")
    list_admins(settings, "ADM001")

    assert acc.check_sign_in(settings, "ADM001", GOOD).kind == "pending"
