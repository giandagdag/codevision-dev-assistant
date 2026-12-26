"""Fix G40 Part A on the server: access ends at the next click (A1 to A4, A6, A7; T2 to T6)."""

import json
import logging
import os
import sqlite3

import pytest
from flask import session

from agents import da_accounts, da_admin_access, da_admin_list, da_current_user
from agents.da_admin_access import is_admin, lost_admin_role
from agents.da_current_user import NotAdmin, current_user, require_admin
from db_table_functions import da_db
from tests.test_da_g29_session import GOOD, make_account, make_app
from web import da_sign_in
from web.da_sign_in import ROLE_HEADER

DASH = "/_dash-update-component"


@pytest.fixture(autouse=True)
def strict(monkeypatch, tmp_path):
    monkeypatch.setattr(da_current_user, "SIGN_IN_OFF_FOR_TESTS", False)
    monkeypatch.setattr(da_sign_in, "OPEN_PATHS", (*da_sign_in.OPEN_PATHS, "/_test_sign_in"))
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path / "index"))


@pytest.fixture
def settings(make_settings):
    made = make_settings()
    make_account(made)
    make_account(made, "ADM001")
    write_admins(made, "ADM001")
    return made


def admins_file(settings):
    return settings.db_path.parent / "da_admins.json"


def write_admins(settings, *lan_ids):
    people = [{"lan_id": lan_id, "name": f"Person {lan_id}"} for lan_id in lan_ids]
    admins_file(settings).write_text(json.dumps(people), encoding="utf-8")


def app_with_clicks(settings, clicks: list):
    """The small app of G29 with two more Dash addresses: what a click does is written in
    `clicks`, so a test sees that nothing was done."""
    server = make_app(settings)

    @server.post("/_dash-test-admin")
    def admin_click():
        try:
            require_admin()
        except NotAdmin:
            clicks.append("refused")
            return "{}"
        clicks.append("admin action")
        return "{}"

    @server.post("/_dash-test-own")
    def own_click():
        clicks.append(current_user()["lan_id"])
        return "{}"

    return server


def open_tab(server, lan_id):
    client = server.test_client()
    client.get(f"/_test_sign_in?id={lan_id}")
    return client


# --- A1, A2: a disabled or reset account ---


def test_g40_1_a_disabled_person_is_refused_at_the_next_click(settings):
    clicks = []
    tab = open_tab(app_with_clicks(settings, clicks), "DEV001")
    assert tab.post("/_dash-test-own").status_code == 200
    da_accounts.disable(settings, "DEV001", "ADM001")

    refused = tab.post("/_dash-test-own")

    assert refused.status_code == 401
    assert refused.get_json()["go"] == "/login?m=disabled"
    assert clicks == ["DEV001"]  # only the click before
    with tab.session_transaction() as saved:
        assert "lan_id" not in saved and "role" not in saved


def test_a_second_tab_hears_the_same_reason_and_a_new_sign_in_forgets_it(settings):
    server = app_with_clicks(settings, [])
    tab = open_tab(server, "DEV001")
    da_accounts.disable(settings, "DEV001", "ADM001")
    tab.post(DASH)

    assert tab.post(DASH).get_json()["go"] == "/login?m=disabled"  # the cookie is shared
    da_accounts.enable(settings, "DEV001", "ADM001")
    tab.get("/_test_sign_in?id=DEV001")
    assert tab.post(DASH).status_code == 200
    with tab.session_transaction() as saved:
        assert "ended" not in saved


def test_a_reset_password_is_refused_with_its_own_reason(settings):
    tab = open_tab(app_with_clicks(settings, []), "DEV001")
    da_accounts.reset_password(settings, "DEV001", "ADM001")

    refused = tab.post(DASH)

    assert (refused.status_code, refused.get_json()["go"]) == (401, "/login?m=reset")


def test_the_layout_call_is_checked_and_script_files_are_not(settings, monkeypatch):
    server = make_app(settings)

    @server.get("/_dash-layout")
    def layout():
        return "layout"

    @server.get("/_dash-component-suites/x.js")
    def script():
        return "script"

    tab = open_tab(server, "DEV001")
    da_accounts.disable(settings, "DEV001", "ADM001")

    assert tab.get("/_dash-component-suites/x.js").text == "script"
    assert tab.get("/_dash-layout").status_code == 401


def test_t4_an_idle_session_goes_to_a_plain_sign_in(settings, monkeypatch):
    tab = open_tab(make_app(settings), "DEV001")
    start = da_sign_in.clock()
    monkeypatch.setattr(da_sign_in, "clock", lambda: start + 31 * 60)

    refused = tab.post(DASH)

    assert (refused.status_code, refused.get_json()["go"]) == (401, "/login")
    assert tab.post(DASH).get_json()["go"] == "/login"


def test_a_call_that_waits_for_a_new_password_names_that_page(settings):
    tab = open_tab(make_app(settings), "DEV001")
    with tab.session_transaction() as saved:
        saved["must_change"] = True

    refused = tab.post(DASH)

    assert (refused.status_code, refused.get_json()["go"]) == (403, "/change-password")


# --- A3, A4: the Admin list ---


def test_g40_2_a_person_taken_off_the_list_loses_the_role_before_the_click(settings):
    clicks = []
    tab = open_tab(app_with_clicks(settings, clicks), "ADM001")
    assert tab.post("/_dash-test-admin").headers[ROLE_HEADER] == "Admin"
    write_admins(settings, "OTHER1")

    answer = tab.post("/_dash-test-admin")

    assert clicks == ["admin action", "refused"]
    assert answer.status_code == 200 and answer.headers[ROLE_HEADER] == "Developer"
    assert tab.post("/_dash-test-own").status_code == 200  # still signed in, own work goes on
    assert tab.get("/who").text == "ADM001/Developer"


def test_a_page_open_takes_the_role_away_too(settings):
    tab = open_tab(make_app(settings), "ADM001")
    write_admins(settings, "OTHER1")

    assert tab.get("/who").text == "ADM001/Developer"


def test_a_new_admin_still_signs_in_again(settings):
    tab = open_tab(make_app(settings), "DEV001")
    write_admins(settings, "ADM001", "DEV001")

    assert tab.post(DASH).headers[ROLE_HEADER] == "Developer"
    tab.get("/_test_sign_in?id=DEV001")
    assert tab.get("/who").text == "DEV001/Admin"


def test_t3_an_unreadable_list_keeps_the_role_and_logs_one_line(settings, caplog):
    server = make_app(settings)
    tab = open_tab(server, "ADM001")
    admins_file(settings).write_text("[{ one typing mistake", encoding="utf-8")

    with caplog.at_level(logging.WARNING):
        roles = [tab.post(DASH).headers[ROLE_HEADER] for _ in range(5)]
        new_tab = open_tab(server, "ADM001")

    assert roles == ["Admin"] * 5
    assert new_tab.get("/who").text == "ADM001/Developer"  # a new sign-in gets no Admin role
    assert len([r for r in caplog.records if "Admin list file" in r.message]) == 1

    write_admins(settings, "ADM001")  # repaired, no restart
    assert is_admin(settings, "ADM001")
    write_admins(settings, "OTHER1")
    assert tab.post(DASH).headers[ROLE_HEADER] == "Developer"


def test_a_file_that_cannot_be_opened_is_tried_again_and_logged_once(settings, monkeypatch, caplog):
    path = type(admins_file(settings))
    real = path.read_text
    broken = [True]

    def read_text(self, *args, **kwargs):
        if broken[0] and self.name == "da_admins.json":
            raise PermissionError("made-up: no permission")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(path, "read_text", read_text)
    write_admins(settings, "ADM001", "OTHER1")  # changed, so it has to be read again
    with caplog.at_level(logging.WARNING):
        assert [lost_admin_role(settings, "ADM001") for _ in range(3)] == [False] * 3
    assert len([r for r in caplog.records if "Admin list file" in r.message]) == 1

    broken[0] = False  # the permission is back: the time of the file did not change
    assert is_admin(settings, "ADM001")


def test_a4_the_list_is_read_again_only_when_the_file_changed(settings, monkeypatch):
    reads = []
    real = da_admin_list._parse
    monkeypatch.setattr(da_admin_list, "_parse", lambda text: reads.append(1) or real(text))
    long_ago = os.stat(admins_file(settings)).st_mtime_ns - 3600 * 1_000_000_000

    def saved_at(when, *lan_ids):
        write_admins(settings, *lan_ids)
        os.utime(admins_file(settings), ns=(when, when))

    saved_at(long_ago, "ADM001", "OTHER1")
    for _ in range(4):
        assert is_admin(settings, "OTHER1")
    assert len(reads) == 1

    saved_at(long_ago + 1_000_000_000, "ADM001", "OTHER2")  # the same size: the time tells it
    assert not is_admin(settings, "OTHER1") and not is_admin(settings, "OTHER1")
    assert len(reads) == 2


def test_a_file_that_breaks_during_the_check_takes_no_role_away(settings, monkeypatch):
    answers = [
        da_admin_list.AdminList(people=(("ADM001", "Person"),), from_file=True),
        da_admin_list.AdminList(error="made-up", from_file=True),
    ]
    monkeypatch.setattr(da_admin_access, "load_admin_list", lambda _settings: answers.pop(0))

    assert not lost_admin_role(settings, "ADM001")


def test_a_missing_file_uses_the_ids_of_the_settings(make_settings):
    settings = make_settings(admin_ids=("ADM001",))

    assert not lost_admin_role(settings, "adm001")
    assert lost_admin_role(settings, "DEV001")


# --- T5: an own password change ---


def test_t5_a_slow_call_does_not_bring_the_old_session_back(settings):
    server = make_app(settings)

    @server.post("/_dash-test-slow")
    def slow():  # while this AI call runs, the person changes the password in another tab
        da_accounts.change_password(settings, "DEV001", GOOD, GOOD + "2", GOOD + "2")
        return "{}"

    tab = open_tab(server, "DEV001")
    answer = tab.post("/_dash-test-slow")

    assert answer.status_code == 200
    assert "Set-Cookie" not in answer.headers


def test_t5_a_call_sent_just_before_the_new_cookie_only_loads_the_page_again(settings):
    tab = open_tab(make_app(settings), "DEV001")
    da_accounts.change_password(settings, "DEV001", GOOD, GOOD + "2", GOOD + "2")

    refused = tab.post(DASH)

    assert (refused.status_code, refused.get_json()["go"]) == (401, "")
    assert "Set-Cookie" not in refused.headers  # the new cookie of the other tab stays
    # a really old session, in another browser, is signed out by that page load
    assert tab.get("/").headers["Location"] == "/login?m=reset"


def test_a_slow_call_of_a_person_who_was_disabled_writes_no_cookie(settings):
    server = make_app(settings)

    @server.post("/_dash-test-slow")
    def slow():
        da_accounts.disable(settings, "DEV001", "ADM001")
        return "{}"

    assert "Set-Cookie" not in open_tab(server, "DEV001").post("/_dash-test-slow").headers


def test_an_ordinary_call_still_renews_the_session(settings, monkeypatch):
    tab = open_tab(make_app(settings), "DEV001")
    start = da_sign_in.clock()
    for minutes in (20, 40, 60):  # never 30 minutes apart
        monkeypatch.setattr(da_sign_in, "clock", lambda m=minutes: start + m * 60)
        assert tab.post(DASH).status_code == 200


# --- A6 and A7 ---


def test_a6_a_background_build_has_no_session_to_lose(settings):
    assert current_user(settings, background=True)["lan_id"] == "system"


@pytest.fixture
def held(settings, monkeypatch):
    """A function that holds the database with the given lock, as another save does."""
    monkeypatch.setattr(da_db, "BUSY_TIMEOUT_SECONDS", 0.05)
    held_by = []

    def hold(kind):
        conn = sqlite3.connect(settings.db_path, isolation_level=None)
        conn.execute(f"BEGIN {kind}")
        held_by.append(conn)
        return conn

    yield hold
    for conn in held_by:
        conn.close()


def test_t6_a_busy_database_signs_nobody_out(settings, held):
    tab = open_tab(make_app(settings), "DEV001")
    conn = held("EXCLUSIVE")

    assert tab.post(DASH).status_code == 500  # the call fails as today

    conn.execute("ROLLBACK")
    assert tab.post(DASH).status_code == 200
    with tab.session_transaction() as saved:
        assert saved["lan_id"] == "DEV001"


def test_t6_an_ordinary_save_of_somebody_else_does_not_stop_the_check(settings, held):
    tab = open_tab(make_app(settings), "DEV001")
    held("IMMEDIATE")

    assert tab.post(DASH).status_code == 200


def test_t6_busy_only_at_the_end_of_a_call(settings, held):
    server = make_app(settings)

    @server.post("/_dash-test-slow")
    def slow():
        held("EXCLUSIVE")
        return "{}"

    answer = open_tab(server, "DEV001").post("/_dash-test-slow")

    assert answer.status_code == 200  # the click was done, so its answer counts
    assert "Set-Cookie" not in answer.headers


def test_the_switch_of_the_old_tests_turns_all_of_it_off(settings, monkeypatch):
    server = make_app(settings)
    monkeypatch.setattr(da_current_user, "SIGN_IN_OFF_FOR_TESTS", True)

    answer = server.test_client().post(DASH)

    assert answer.status_code == 200 and ROLE_HEADER not in answer.headers


def test_the_ended_word_is_not_a_session(settings):
    server = make_app(settings)
    with server.test_request_context():
        session["ended"] = "disabled"
        assert current_user(settings) is None
