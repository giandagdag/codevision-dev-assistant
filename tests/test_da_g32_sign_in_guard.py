"""G32 Part 1: a side request (tab icon, unknown path) never wipes the form token (#204)."""

import pytest

from agents import da_current_user
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_accounts import get_account
from tests.test_da_g29_sign_in_pages import GOOD, make_account, make_server, sign_in, token_of
from web.da_sign_in_pages import TOKEN_MESSAGE


@pytest.fixture(autouse=True)
def strict(monkeypatch, tmp_path):
    monkeypatch.setattr(da_current_user, "SIGN_IN_OFF_FOR_TESTS", False)
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path / "index"))


@pytest.mark.parametrize("side_path", ["/favicon.ico", "/nowhere"])
def test_request_account_survives_a_side_request(make_settings, side_path):
    settings = make_settings()
    client = make_server(settings).test_client()
    token = token_of(client, "/request-account")
    client.get(side_path)
    page = client.post("/request-account", data={
        "token": token, "lan_id": "NEW001", "full_name": "New One",
        "email": "new@uobgroup.com", "password": GOOD, "confirm": GOOD}).text
    assert TOKEN_MESSAGE not in page
    with open_db(settings.db_path) as conn:
        assert get_account(conn, "NEW001")["status"] == "pending"


@pytest.mark.parametrize("side_path", ["/favicon.ico", "/nowhere"])
def test_sign_in_survives_a_side_request(make_settings, side_path):
    settings = make_settings()
    make_account(settings)
    client = make_server(settings).test_client()
    token = token_of(client, "/login")
    client.get(side_path)
    reply = client.post("/login", data={"token": token, "lan_id": "DEV001", "password": GOOD})
    assert reply.status_code == 302 and reply.headers["Location"] == "/"


def test_idle_signed_in_session_is_still_cleared(make_settings, monkeypatch):
    settings = make_settings()
    make_account(settings)
    client = make_server(settings).test_client()
    sign_in(client)
    assert client.get("/").status_code == 200
    from web import da_sign_in
    real = da_sign_in.clock
    monkeypatch.setattr(da_sign_in, "clock", lambda: real() + settings.session_idle_minutes * 61)
    reply = client.get("/")
    assert reply.status_code == 302 and reply.headers["Location"].startswith("/login")
    with client.session_transaction() as session:
        assert "lan_id" not in session
