"""G29 step 12: the Admin console Users tab (A-1 to A-4, A-6; G29-5, -6, -8, -13)."""

import json

import pytest
from dash import Dash
from dash.exceptions import PreventUpdate

from agents import da_accounts as accounts
from agents import da_current_user
from agents.da_admin_audit import read_admin_events
from agents.da_current_user import NotAdmin
from agents.da_users_actions import run_user_action
from agents.da_users_list import admin_card, counts, filter_rows, user_rows
from callbacks.screen_callbacks import da_admin_users_callbacks as cb
from layouts.da_admin_address import tab_and_view
from tests.da_tree import all_text

PASSWORD = "a-long-first-password"


def as_person(monkeypatch, tmp_path, lan_id, role="Admin", name="Boss Lee"):
    monkeypatch.setattr(da_current_user, "SIGN_IN_OFF_FOR_TESTS", False)
    person = {"lan_id": lan_id, "name": name, "role": role}
    monkeypatch.setattr(da_current_user, "current_user", lambda *a, **k: person)
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path))


def ask(settings, lan_id, name="Dee Tan"):
    result = accounts.request_account(
        settings, lan_id, name, f"{lan_id.lower()}@uobgroup.com", PASSWORD, PASSWORD
    )
    assert result.ok, result.errors


@pytest.fixture
def settings(make_settings, tmp_path):
    return make_settings(admin_ids=("BOSS01",), admins_file=None)


def test_the_address_key_opens_the_users_tab():
    assert tab_and_view("?tab=users") == ("users", None)


def test_g29_5_the_first_click_wins_and_the_second_says_who(settings, monkeypatch, tmp_path):
    ask(settings, "DEE001")
    as_person(monkeypatch, tmp_path, "BOSS01")
    assert run_user_action(settings, "approve", "DEE001").ok
    again = run_user_action(settings, "approve", "DEE001")
    assert not again.ok and again.message == "Already approved by Boss Lee."
    assert [e["kind"] for e in read_admin_events() if e["kind"] == "account_approved"] == [
        "account_approved"
    ]


def test_reject_needs_a_reason_of_200_characters_at_most(settings, monkeypatch, tmp_path):
    ask(settings, "DEE001")
    as_person(monkeypatch, tmp_path, "BOSS01")
    assert not run_user_action(settings, "reject", "DEE001", reason=" ").ok
    assert not run_user_action(settings, "reject", "DEE001", reason="x" * 201).ok
    assert run_user_action(settings, "reject", "DEE001", reason="Not on the team").ok


def test_an_action_for_the_wrong_status_changes_nothing(settings, monkeypatch, tmp_path):
    ask(settings, "DEE001")  # pending
    as_person(monkeypatch, tmp_path, "BOSS01")
    for action in ("edit", "reset", "disable", "unlock", "enable"):
        assert not run_user_action(settings, action, "DEE001").ok
    assert user_rows(settings, "BOSS01")[0].status == "pending"


def test_an_admin_cannot_disable_themself(settings, monkeypatch, tmp_path):
    ask(settings, "BOSS01", "Boss Lee")
    as_person(monkeypatch, tmp_path, "BOSS01")
    run_user_action(settings, "approve", "BOSS01")
    result = run_user_action(settings, "disable", "BOSS01")
    assert not result.ok and "own account" in result.message
    assert user_rows(settings, "BOSS01")[0].note == "You"


def test_g29_8_reset_shows_the_password_once_and_keeps_it_out_of_the_database_and_audit(
    settings, monkeypatch, tmp_path
):
    ask(settings, "DEE001")
    as_person(monkeypatch, tmp_path, "BOSS01")
    run_user_action(settings, "approve", "DEE001")

    result = run_user_action(settings, "reset", "DEE001")

    assert result.ok and len(result.temp_password) == 16
    card = cb.users.temp_password_card("Dee Tan", result.temp_password)
    assert result.temp_password in all_text(card)
    assert result.temp_password.encode() not in settings.db_path.read_bytes()
    assert result.temp_password not in json.dumps(read_admin_events())
    assert accounts.check_sign_in(settings, "DEE001", result.temp_password).must_change_password


def test_unlock_and_enable_and_disable_work_on_the_right_status(settings, monkeypatch, tmp_path):
    ask(settings, "DEE001")
    as_person(monkeypatch, tmp_path, "BOSS01")
    run_user_action(settings, "approve", "DEE001")
    for _ in range(5):
        accounts.check_sign_in(settings, "DEE001", "wrong-password")
    assert user_rows(settings, "BOSS01")[0].status == "locked"
    assert run_user_action(settings, "unlock", "DEE001").ok
    assert run_user_action(settings, "disable", "DEE001").ok
    assert user_rows(settings, "BOSS01")[0].status == "disabled"
    assert run_user_action(settings, "enable", "DEE001").ok
    assert user_rows(settings, "BOSS01")[0].status == "active"


def test_edit_saves_name_and_email_and_refuses_a_taken_email(settings, monkeypatch, tmp_path):
    ask(settings, "DEE001")
    ask(settings, "EVA001", "Eva Ng")
    as_person(monkeypatch, tmp_path, "BOSS01")
    run_user_action(settings, "approve", "DEE001")
    assert not run_user_action(
        settings, "edit", "DEE001", name="Dee T", email="eva001@uobgroup.com"
    ).ok
    assert run_user_action(settings, "edit", "DEE001", name="Dee T", email="dee@uobgroup.com").ok
    assert user_rows(settings, "BOSS01")[0].full_name == "Dee T"


def test_the_list_counts_filters_and_shows_the_role_from_the_admin_list(
    settings, monkeypatch, tmp_path
):
    ask(settings, "DEE001")
    ask(settings, "BOSS01", "Boss Lee")
    as_person(monkeypatch, tmp_path, "BOSS01")
    run_user_action(settings, "approve", "BOSS01")
    rows = user_rows(settings, "BOSS01")

    assert counts(rows)["all"] == 2 and counts(rows)["pending"] == 1 and counts(rows)["active"] == 1
    assert [r.lan_id for r in filter_rows(rows, "dee", "all")] == ["DEE001"]
    assert [r.lan_id for r in filter_rows(rows, "", "active")] == ["BOSS01"]
    assert {r.lan_id: r.role for r in rows} == {"DEE001": "Developer", "BOSS01": "Admin"}


def test_a4_the_admin_list_card_says_signed_up_or_no_account_yet(
    make_settings, monkeypatch, tmp_path
):
    path = tmp_path / "da_admins.json"
    path.write_text(json.dumps([
        {"lan_id": "BOSS01", "name": "Boss Lee"}, {"lan_id": "NEW001", "name": "New Admin"},
    ]), encoding="utf-8")  # fmt: skip
    settings = make_settings(admins_file=path)
    ask(settings, "BOSS01", "Boss Lee")

    error, people = admin_card(settings)

    assert error == ""
    assert people == [("BOSS01", "Boss Lee", True), ("NEW001", "New Admin", False)]
    text = all_text(cb.users.admins_card(error, people))
    assert "Signed up" in text and "No account yet" in text


def test_draw_users_draws_for_an_admin_and_refuses_a_developer(settings, monkeypatch, tmp_path):
    ask(settings, "DEE001")
    as_person(monkeypatch, tmp_path, "BOSS01")
    table, chips, card = cb.draw_users(settings, "users", "", "all")
    assert "DEE001" in all_text(table) and chips[0]["label"] == "All (1)"
    assert "Approve" in all_text(table) and "Reject" in all_text(table)
    with pytest.raises(PreventUpdate):
        cb.draw_users(settings, "overview", "", "all")  # another tab: nothing drawn
    as_person(monkeypatch, tmp_path, "DEV001", "Developer")
    with pytest.raises(PreventUpdate):
        cb.draw_users(settings, "users", "", "all")


def test_g29_13_a_developer_session_is_refused_on_every_users_function(
    settings, monkeypatch, tmp_path
):
    ask(settings, "DEE001")
    as_person(monkeypatch, tmp_path, "DEV001", "Developer")
    with pytest.raises(NotAdmin):
        run_user_action(settings, "approve", "DEE001")
    with pytest.raises(PreventUpdate):
        cb.open_confirm(settings, "approve", "DEE001")
    pending = {"action": "approve", "lan_id": "DEE001", "name": "x"}
    with pytest.raises(PreventUpdate):
        cb.confirm_action(settings, pending, "", "", "")
    assert user_rows(settings, "BOSS01")[0].status == "pending"
    assert {e["kind"] for e in read_admin_events()} >= {"access_denied"}


def test_the_confirm_box_keeps_open_on_a_failure_and_closes_on_success(
    settings, monkeypatch, tmp_path
):
    ask(settings, "DEE001")
    as_person(monkeypatch, tmp_path, "BOSS01")
    opened = cb.open_confirm(settings, "reject", "DEE001")
    assert opened[0] is True and opened[3] == cb.users.SHOW and opened[4] == cb.users.HIDE
    pending = opened[1]
    still_open, message, *_ = cb.confirm_action(settings, pending, "", "", "")
    assert still_open is True and "reason" in message
    closed, message, token, side = cb.confirm_action(settings, pending, "No such team", "", "")
    assert closed is False and message == "" and token and side == []


def test_the_callbacks_register_without_a_clash():
    app = Dash(__name__, suppress_callback_exceptions=True)
    cb.register_da_admin_users_callbacks(app)
    assert len(app.callback_map) == 3
