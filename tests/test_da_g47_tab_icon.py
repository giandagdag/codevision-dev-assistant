"""Fix G47: the CodeVision icon on the browser tab. The icons here are made-up bytes, never the real
one. All tests run on the app from `create_app()`, with the sign-in on."""

import re
import subprocess
from hashlib import sha256
from pathlib import Path

import pytest

from agents import da_current_user
from db_table_functions.da_db import open_db
from db_table_functions.db_tbl_da_accounts import get_account
from layouts.da_admin_page import ADMIN_PATH
from layouts.da_capability_map_view import MAP_PATH
from layouts.da_inbox_page import INBOX_PATH
from tests.da_brand_files import grey_png, put_logo
from tests.test_da_g29_server_wiring import make_app
from tests.test_da_g29_sign_in_pages import GOOD, make_account, sign_in, token_of
from web import da_brand, da_sign_in
from web.da_brand import ICO_START, MAX_BYTES, TAB_ICON
from web.da_sign_in_pages import TOKEN_MESSAGE

ROOT = Path(__file__).resolve().parent.parent
ICON = ICO_START + b"a made-up icon"
DASH_PAGES = ("/", ADMIN_PATH, INBOX_PATH, MAP_PATH)
WITH_AND_WITHOUT =pytest.mark.parametrize("data", [ICON, None], ids=["icon", "no icon"])
BAD_FILES = {  # {test name: (what is there, the reason in the log)}
    "empty": (b"", "not an ICO"),
    "text": (b"just some text", "not an ICO"),
    "renamed png": (grey_png(16, 16), "not an ICO"),
    "too big": (ICO_START + b"x" * (MAX_BYTES - 3), "over 1 MB"),
    "folder": ("folder", "cannot be read"),
}


@pytest.fixture(autouse=True)
def strict(monkeypatch, tmp_path):
    monkeypatch.setattr(da_current_user, "SIGN_IN_OFF_FOR_TESTS", False)
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path / "index"))


@pytest.fixture
def app_and_settings(make_settings, monkeypatch):
    settings, app = make_app(make_settings, monkeypatch, admin_ids=("ADM001",))
    return app, settings


@pytest.fixture
def signed_out(app_and_settings):
    return app_and_settings[0].server.test_client()


@pytest.fixture
def signed_in(app_and_settings):
    app, settings = app_and_settings
    make_account(settings, "ADM001")
    client = app.server.test_client()
    assert sign_in(client, "ADM001").headers["Location"] == "/"
    return client


def put_icon(data) -> None:
    if data == "folder":
        (da_brand.BRAND_DIR / TAB_ICON).mkdir(parents=True)
    elif data is not None:
        put_logo(TAB_ICON, data)


def icon_log(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name.endswith(("da_brand", "da_tab_icon"))]


def test_g47_1_the_icon_is_sent_signed_out_and_signed_in(signed_out, signed_in):
    put_icon(ICON)

    for client in (signed_out, signed_in):
        reply = client.get("/favicon.ico")
        assert (reply.status_code, reply.mimetype, reply.data) == (200, "image/x-icon", ICON)
        assert reply.headers["Cache-Control"] == "no-cache"


def test_g47_3_no_file_gives_an_empty_answer_and_no_log_line(signed_out, signed_in, caplog):
    for client in (signed_out, signed_in):
        reply = client.get("/favicon.ico")
        assert (reply.status_code, reply.data) == (204, b"")
        assert reply.headers["Cache-Control"] == "no-cache"  # a file copied in later must show
    assert icon_log(caplog) == []


@pytest.mark.parametrize("data, reason", BAD_FILES.values(), ids=BAD_FILES)
def test_g47_4_a_bad_file_gives_an_empty_answer_and_the_reason(signed_out, caplog, data, reason):
    put_icon(data)

    reply = signed_out.get("/favicon.ico")

    assert (reply.status_code, reply.data) == (204, b"")
    [line] = icon_log(caplog)
    assert "favicon.ico is not used" in line and reason in line


def icons_named(page: str) -> list[str]:
    """The address in every icon line of a page. Dash writes " around a value, our pages write '."""
    icons = [tag for tag in re.findall(r"<link[^>]*>", page) if re.search(r"rel=.[^\"']*icon", tag)]
    return [re.search(r"href=[\"']([^\"']*)", tag).group(1) for tag in icons]


def address_of(data: bytes) -> str:
    return f"/favicon.ico?v={sha256(data).hexdigest()[:8]}"


def sign_in_pages(app, settings) -> list[str]:
    """The four sign-in pages, each fetched the way a person gets there."""
    make_account(settings)
    client = app.server.test_client()
    pages = [client.get("/login").text, client.get("/request-account").text]
    pages.append(client.post("/request-account", data={
        "token": token_of(client, "/request-account"), "lan_id": "NEW001", "full_name": "New One",
        "email": "new@uobgroup.com", "password": GOOD, "confirm": GOOD}).text)
    sign_in(client)
    pages.append(client.get("/change-password").text)
    headings = ("Sign in", "Request an account", "Request sent", "Set a new password")
    for heading, page in zip(headings, pages, strict=True):
        assert f"<h1>{heading}</h1>" in page
    return pages


def test_g47_2_every_page_names_the_icon_once(app_and_settings, signed_in):
    put_icon(ICON)

    pages = sign_in_pages(*app_and_settings) + [signed_in.get(path).text for path in DASH_PAGES]

    assert [icons_named(page) for page in pages] == [[address_of(ICON)]] * 8


@pytest.mark.parametrize("data, reason", [(None, ""), *BAD_FILES.values()],
                         ids=["no file", *BAD_FILES])
def test_g47_3_and_4_pages_without_a_usable_file_stay_as_they_were(
        app_and_settings, signed_in, caplog, data, reason):
    put_icon(data)

    for page in sign_in_pages(*app_and_settings):
        assert icons_named(page) == []
    for path in DASH_PAGES:
        [address] = icons_named(signed_in.get(path).text)
        assert address.startswith("/_favicon.ico?v=")
    lines = icon_log(caplog)
    assert bool(lines) == (data is not None)
    assert all("favicon.ico is not used" in line and reason in line for line in lines)


def test_g47_5_a_new_file_shows_at_the_next_page_load(signed_out, signed_in):
    assert icons_named(signed_out.get("/login").text) == []

    for data in (ICON, ICON + b" with a change"):
        put_icon(data)
        assert icons_named(signed_out.get("/login").text) == [address_of(data)]
        assert icons_named(signed_in.get("/").text) == [address_of(data)]
        assert signed_out.get(address_of(data)).data == data


def test_an_icon_of_exactly_1_mb_is_used(signed_out):
    put_icon(ICO_START + b"x" * (MAX_BYTES - 4))

    assert len(signed_out.get("/favicon.ico").data) == MAX_BYTES


def test_g47_6_nothing_else_is_open(signed_out, signed_in):
    put_icon(ICON)

    for path in ("/assets/brand/favicon.ico", "/assets/any.css", "/_favicon.ico"):
        reply = signed_out.get(path)
        assert reply.status_code == 302 and reply.headers["Location"].startswith("/login?next=")
    for client in (signed_out, signed_in):
        assert ICON not in client.get("/favicon.ico/x").data
    assert da_sign_in.OPEN_PATHS == ("/login", "/request-account", "/logout", "/favicon.ico")


@WITH_AND_WITHOUT
def test_g47_7_the_answer_never_sends_the_session_cookie(signed_in, data):
    put_icon(data)

    assert "Set-Cookie" in signed_in.get("/").headers  # a page does send it
    assert "Set-Cookie" not in signed_in.get("/favicon.ico").headers


@WITH_AND_WITHOUT
def test_g47_8_an_icon_request_keeps_the_sign_in_forms(app_and_settings, data):
    app, settings = app_and_settings
    put_icon(data)
    make_account(settings)
    client = app.server.test_client()

    token = token_of(client, "/request-account")
    client.get("/favicon.ico")
    page = client.post("/request-account", data={
        "token": token, "lan_id": "NEW001", "full_name": "New One",
        "email": "new@uobgroup.com", "password": GOOD, "confirm": GOOD}).text
    assert TOKEN_MESSAGE not in page
    with open_db(settings.db_path) as conn:
        assert get_account(conn, "NEW001")["status"] == "pending"

    token = token_of(client, "/login")
    client.get("/favicon.ico")
    reply = client.post("/login", data={"token": token, "lan_id": "DEV001", "password": GOOD})
    assert reply.status_code == 302 and reply.headers["Location"] == "/"


@pytest.mark.skipif(not (ROOT / ".git").exists(), reason="a ZIP copy has no .git folder")
def test_g47_9_git_ignores_the_real_icon():
    done = subprocess.run(["git", "check-ignore", f"assets/brand/{TAB_ICON}"], cwd=ROOT,
                          capture_output=True)
    assert done.returncode == 0
