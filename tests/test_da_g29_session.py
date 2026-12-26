from datetime import UTC, datetime

import pytest
from flask import Flask, session

from agents import da_accounts, da_current_user
from agents.da_current_user import NotAdmin, NotSignedIn, current_user, require_admin
from web import da_sign_in
from web.da_sign_in import install_sign_in, safe_next, start_session

GOOD = "correct horse battery"
NOW = datetime(2026, 12, 21, 3, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def strict(monkeypatch, tmp_path):
    monkeypatch.setattr(da_current_user, "SIGN_IN_OFF_FOR_TESTS", False)
    # The test's own sign-in route must be reachable with no session, like /login is.
    monkeypatch.setattr(da_sign_in, "OPEN_PATHS", (*da_sign_in.OPEN_PATHS, "/_test_sign_in"))
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path / "index"))


def make_account(settings, lan_id="DEV001"):
    email = f"{lan_id.lower()}@uobgroup.com"
    da_accounts.request_account(settings, lan_id, "Dee One", email, GOOD, GOOD, now=NOW)
    da_accounts.approve(settings, lan_id, "ADM001")


def make_app(settings):
    server = Flask(__name__)
    install_sign_in(server, settings)

    @server.get("/")
    def home():
        return "home"

    @server.get("/login")
    def login():
        return "login page"

    @server.post("/_dash-update-component")
    def dash():
        return "{}"

    @server.get("/who")
    def who():
        return current_user()["lan_id"] + "/" + current_user()["role"]

    @server.get("/_test_sign_in")
    def sign_in():
        from flask import request

        from db_table_functions.da_db import open_db
        from db_table_functions.db_tbl_da_accounts import get_account

        with open_db(settings.db_path) as conn:
            row = get_account(conn, request.args["id"])
        start_session(settings, row["lan_id"], row["full_name"], row["session_version"], False)
        return "ok"

    return server


def test_g29_1_no_session_redirects_pages_and_refuses_dash_posts(make_settings):
    client = make_app(make_settings()).test_client()

    page = client.get("/")
    assert page.status_code == 302 and page.headers["Location"].startswith("/login?next=")
    assert client.post("/_dash-update-component").status_code == 401
    assert client.get("/login").status_code == 200  # the sign-in page itself stays open


def test_signed_in_user_gets_through_and_role_comes_from_the_admin_list(make_settings):
    settings = make_settings(admin_ids=("ADM001",))
    make_account(settings)
    make_account(settings, "ADM001")
    dev, admin = (make_app(settings).test_client() for _ in range(2))

    dev.get("/_test_sign_in?id=DEV001")
    admin.get("/_test_sign_in?id=ADM001")

    assert dev.get("/who").text == "DEV001/Developer"
    assert admin.get("/who").text == "ADM001/Admin"


def test_cookie_flags_and_session_holds_no_password_or_hash(make_settings):
    settings = make_settings(cookie_secure=True)
    make_account(settings)
    client = make_app(settings).test_client()

    cookie = client.get("/_test_sign_in?id=DEV001").headers["Set-Cookie"]

    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie and "Secure" in cookie
    with client.session_transaction() as saved:
        keys = {"lan_id", "name", "role", "v", "must_change", "token", "seen", "_permanent"}
        assert set(saved) == keys
        assert GOOD not in str(dict(saved)) and "pbkdf2" not in str(dict(saved))
        assert "scrypt" not in str(dict(saved))


def test_g29_17_idle_for_30_minutes_goes_to_login(make_settings, monkeypatch):
    settings = make_settings()
    make_account(settings)
    client = make_app(settings).test_client()
    client.get("/_test_sign_in?id=DEV001")
    assert client.get("/").status_code == 200

    start = da_sign_in.clock()
    monkeypatch.setattr(da_sign_in, "clock", lambda: start + 29 * 60)
    assert client.get("/").status_code == 200  # renewed at this request
    monkeypatch.setattr(da_sign_in, "clock", lambda: start + 29 * 60 + 31 * 60)
    assert client.get("/").status_code == 302


def test_w4_disabled_account_is_signed_out_at_the_next_page_open(make_settings):
    settings = make_settings()
    make_account(settings)
    client = make_app(settings).test_client()
    client.get("/_test_sign_in?id=DEV001")
    da_accounts.disable(settings, "DEV001", "ADM001")

    page = client.get("/")

    assert page.status_code == 302 and page.headers["Location"] == "/login?m=disabled"
    assert client.get("/").headers["Location"].startswith("/login?next=")  # session is gone


def test_w4_reset_password_signs_the_old_session_out(make_settings):
    settings = make_settings()
    make_account(settings)
    client = make_app(settings).test_client()
    client.get("/_test_sign_in?id=DEV001")
    da_accounts.reset_password(settings, "DEV001", "ADM001")

    assert client.get("/").headers["Location"] == "/login?m=reset"


def test_a_dash_post_reads_the_account_row_too(make_settings):
    settings = make_settings()
    make_account(settings)
    client = make_app(settings).test_client()
    client.get("/_test_sign_in?id=DEV001")
    da_accounts.disable(settings, "DEV001", "ADM001")

    # Fix G40 A1: the check runs on every callback too, not only when a page opens (W-4).
    assert client.post("/_dash-update-component").status_code == 401


def test_form_token_and_next_address(make_settings):
    server = Flask(__name__)
    server.secret_key = "k"
    with server.test_request_context():
        token = da_sign_in.form_token()
        assert da_sign_in.token_is_good(token)
        assert not da_sign_in.token_is_good("") and not da_sign_in.token_is_good("other")
        session.clear()
        assert not da_sign_in.token_is_good(token)
    for bad in ("//evil.example", "https://x.example/a", "/\\evil", "", None, "evil"):
        assert safe_next(bad) == "/"
    assert safe_next("/admin?tab=users") == "/admin?tab=users"


def test_current_user_outside_a_request_and_the_test_switch(make_settings, monkeypatch):
    settings = make_settings(admin_ids=("boss-01",), developer_id="boss-01")

    with pytest.raises(NotSignedIn):
        current_user()
    assert current_user(background=True)["lan_id"] == "system"
    monkeypatch.setattr(da_current_user, "SIGN_IN_OFF_FOR_TESTS", True)
    assert current_user(settings) == {"lan_id": "boss-01", "name": "boss-01", "role": "Admin"}
    other = make_settings(developer_id="dev-0002")
    assert current_user(other)["role"] == "Developer"
    with pytest.raises(NotAdmin):
        require_admin(other)


def test_require_admin_refuses_a_developer_session(make_settings):
    settings = make_settings()
    make_account(settings)
    server = make_app(settings)

    @server.get("/admin-only")
    def admin_only():
        try:
            require_admin()
        except NotAdmin:
            return "refused"
        return "allowed"

    client = server.test_client()
    client.get("/_test_sign_in?id=DEV001")

    assert client.get("/admin-only").text == "refused"
