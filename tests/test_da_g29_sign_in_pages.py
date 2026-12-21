import re
from datetime import UTC, datetime

import dash
import pytest
from flask import Flask

from agents import da_accounts, da_current_user
from agents.da_admin_audit import read_admin_events
from web import da_sign_in
from web.da_sign_in import install_sign_in
from web.da_sign_in_pages import register_sign_in_pages

GOOD = "correct horse battery"
NOW = datetime(2026, 12, 21, 3, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def strict(monkeypatch, tmp_path):
    monkeypatch.setattr(da_current_user, "SIGN_IN_OFF_FOR_TESTS", False)
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path / "index"))


def make_server(settings, with_dash=False):
    server = Flask(__name__)
    if with_dash:
        dash.Dash(__name__, server=server, pages_folder="")
    install_sign_in(server, settings)
    register_sign_in_pages(server, settings)

    @server.get("/")
    def home():
        return "home"

    return server


def token_of(client, path):
    return re.search(r"name='token' value='([^']+)'", client.get(path).text).group(1)


def sign_in(client, lan_id="DEV001", password=GOOD, extra=None):
    token = token_of(client, "/login")
    data = {"token": token, "lan_id": lan_id, "password": password, **(extra or {})}
    return client.post("/login", data=data)


def make_account(settings, lan_id="DEV001"):
    da_accounts.request_account(settings, lan_id, "Dee One", f"{lan_id.lower()}@uobgroup.com",
                                GOOD, GOOD, now=NOW)
    da_accounts.approve(settings, lan_id, "ADM001")


def test_g29_1_every_flask_rule_is_open_on_purpose_or_guarded(make_settings):
    server = make_server(make_settings(), with_dash=True)
    client = server.test_client()
    checked = 0
    for rule in server.url_map.iter_rules():
        path = re.sub(r"<[^>]+>", "x", rule.rule)
        if rule.rule in da_sign_in.OPEN_PATHS:
            continue
        method = sorted(rule.methods - {"HEAD", "OPTIONS"})[0]
        reply = client.open(path, method=method)
        assert reply.status_code in (302, 401), f"{rule.rule} is not behind the sign-in check"
        checked += 1
    assert checked > 3
    assert client.get("/admin").status_code == 302  # unknown path: still guarded first
    assert client.get("/").headers["Location"].startswith("/login?next=")
    assert client.post("/_dash-update-component").status_code == 401


def test_sign_in_goes_to_the_asked_address_and_never_off_site(make_settings):
    settings = make_settings()
    make_account(settings)
    client = make_server(settings).test_client()

    reply = sign_in(client, extra={"next": "/admin?tab=users"})
    assert reply.headers["Location"] == "/admin?tab=users"
    client = make_server(settings).test_client()
    assert sign_in(client, extra={"next": "//evil.example"}).headers["Location"] == "/"
    assert client.get("/").text == "home"


def test_wrong_password_message_and_form_token_required(make_settings):
    settings = make_settings()
    make_account(settings)
    client = make_server(settings).test_client()

    wrong = sign_in(client, password="wrong password!").text
    assert "That LAN ID or password is not right. 4 tries left before the account locks." in wrong
    assert "Interim sign-in. Bank single sign-on (SSO) will replace it." in wrong
    assert "Forgot your password? Ask an Admin to reset it." in wrong
    assert "Request an account" in wrong and "aria-label" in wrong
    no_token = client.post("/login", data={"lan_id": "DEV001", "password": GOOD})
    assert "try again" in no_token.text and no_token.status_code == 200
    assert client.get("/").status_code == 302  # the tokenless post signed nobody in


def test_pending_rejected_disabled_messages(make_settings):
    settings = make_settings()
    da_accounts.request_account(settings, "PEN001", "Pen", "pen@uobgroup.com", GOOD, GOOD)
    da_accounts.request_account(settings, "REJ001", "Rej", "rej@uobgroup.com", GOOD, GOOD)
    da_accounts.reject(settings, "REJ001", "ADM001", "Not on the team")
    client = make_server(settings).test_client()

    assert "waiting for an Admin to approve it" in sign_in(client, "PEN001").text
    rejected = sign_in(client, "REJ001").text
    assert "Not on the team" in rejected and "You can send a new request" in rejected
    assert "disabled" in client.get("/login?m=disabled").text


def test_request_account_pages_and_admin_code_is_never_judged(make_settings):
    settings = make_settings(admin_setup_code="open-sesame")
    client = make_server(settings).test_client()
    token = token_of(client, "/request-account")
    form = {"token": token, "lan_id": "NEW001", "full_name": "New <b>One</b>",
            "email": "new@uobgroup.com", "password": GOOD, "confirm": GOOD, "setup_code": "wrong"}

    bad = client.post("/request-account", data={**form, "lan_id": "AB", "email": "x@gmail.com"})
    assert "exactly 6 letters or digits" in bad.text and "@uobgroup.com" in bad.text
    assert GOOD not in bad.text  # passwords are never sent back
    sent = client.post("/request-account", data=form).text
    assert ("Request sent. An Admin will check it. You can sign in with LAN ID NEW001 "
            "once it's approved.") in sent
    assert "Back to sign in" in sent
    assert "Admin setup code" in client.get("/request-account").text
    again = client.post("/request-account", data={**form, "lan_id": "NEW001"}).text
    assert "This LAN ID already has an account." in again


def test_html_is_escaped(make_settings):
    settings = make_settings()
    client = make_server(settings).test_client()
    token = token_of(client, "/request-account")
    page = client.post("/request-account", data={
        "token": token, "lan_id": "<script>", "full_name": "x", "email": "<i>@uobgroup.com",
        "password": "a", "confirm": "b"}).text
    assert "<script>alert" not in page and "&lt;script&gt;" in page


def test_forced_change_after_reset_then_session_stays_signed_in(make_settings):
    settings = make_settings()
    make_account(settings)
    temp = da_accounts.reset_password(settings, "DEV001", "ADM001").temp_password
    client = make_server(settings).test_client()

    reply = sign_in(client, password=temp)
    assert reply.headers["Location"] == "/change-password"
    assert client.get("/").headers["Location"] == "/change-password"  # nothing else opens
    token = token_of(client, "/change-password")
    short = client.post("/change-password", data={
        "token": token, "current": temp, "new": "short", "confirm": "short"})
    assert "Use 12 characters or more." in short.text
    new = "brand new password"
    done = client.post("/change-password", data={
        "token": token, "current": temp, "new": new, "confirm": new})
    assert done.headers["Location"] == "/"
    assert client.get("/").text == "home"  # the session survived the version bump
    assert any(e["kind"] == "password_changed" for e in read_admin_events())
    assert client.post("/change-password").status_code == 200  # no token: page again, no change


def test_sign_out_is_a_post_with_a_token_and_is_audited(make_settings):
    settings = make_settings()
    make_account(settings)
    client = make_server(settings).test_client()
    sign_in(client)
    assert client.get("/logout").status_code == 405

    client.post("/logout", data={"token": "forged"})
    assert client.get("/").text == "home"  # a forged sign-out did nothing
    client.post("/logout", data={"token": token_of(client, "/change-password")})

    assert client.get("/").status_code == 302
    events = [e for e in read_admin_events() if e["kind"] == "sign_out"]
    assert events and events[-1]["lan_id"] == "DEV001"
