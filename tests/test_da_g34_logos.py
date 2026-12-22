"""Fix G34, Parts B and C: the logos in the header and on the four sign-in pages (T1 to T4, T6)."""

import re

import pytest

from agents import da_accounts, da_current_user
from tests.da_brand_files import put_logo
from tests.da_tree import all_text, components
from tests.test_da_g29_sign_in_pages import make_account, make_server, sign_in, token_of
from web import da_home_web_server as server
from web import da_sign_in
from web.da_brand import CODEVISION_LOGO, UOB_LOGO, logo_image

USER = {"lan_id": "DEV001", "name": "Dee One", "role": "Developer"}
GOOD = "correct horse battery"
WHICH_FILES = pytest.mark.parametrize(
    "files", [(), (CODEVISION_LOGO,), (UOB_LOGO,), (CODEVISION_LOGO, UOB_LOGO)],
    ids=["none", "codevision", "uob", "both"],
)


@pytest.fixture
def strict(monkeypatch, tmp_path):
    monkeypatch.setattr(da_current_user, "SIGN_IN_OFF_FOR_TESTS", False)
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path / "index"))


@pytest.fixture
def in_a_request(make_settings):
    """The Sign out form in the profile menu needs a session, so the header needs a request."""
    with make_server(make_settings()).test_request_context():
        yield


def test_t1_header_with_both_files(in_a_request):
    put_logo(CODEVISION_LOGO)
    put_logo(UOB_LOGO)

    left, right = server._header(USER).children

    assert left.children[0].alt == "CodeVision" and left.children[0].style == {"height": 32}
    assert left.children[0].src == logo_image(CODEVISION_LOGO)
    assert left.children[1].children == "Developer Assistant"
    profile, divider, uob = right.children
    assert [type(x).__name__ for x in right.children] == ["Menu", "Divider", "Img"]
    assert "DEV001 · Developer" in all_text(profile) and divider.orientation == "vertical"
    assert uob.alt == "UOB" and uob.style == {"height": 28} and uob.src == logo_image(UOB_LOGO)
    assert "CODEVISION" not in all_text(left)


@WHICH_FILES
def test_t2_header_shows_only_what_has_a_file(in_a_request, files):
    for name in files:
        put_logo(name)

    header = server._header(USER)

    alts = [image.alt for image in components(header, "Img")]
    assert alts == ["CodeVision"] * (CODEVISION_LOGO in files) + ["UOB"] * (UOB_LOGO in files)
    assert ("CODEVISION" in all_text(header)) == (CODEVISION_LOGO not in files)
    assert len(components(header, "Divider")) == (1 if UOB_LOGO in files else 0)
    if UOB_LOGO not in files:
        assert type(header.children[1]).__name__ == "Menu"  # as before G34


def four_pages(settings) -> dict[str, str]:
    """{heading: page}, each fetched the way a person gets there."""
    client = make_server(settings).test_client()
    login = client.get("/login")
    ask = client.get("/request-account")
    sent = client.post("/request-account", data={
        "token": token_of(client, "/request-account"), "lan_id": "NEW001", "full_name": "New One",
        "email": "new@uobgroup.com", "password": GOOD, "confirm": GOOD})
    make_account(settings)
    sign_in(client)
    change = client.get("/change-password")
    replies = {"Sign in": login, "Request an account": ask, "Request sent": sent,
               "Set a new password": change}
    assert [reply.status_code for reply in replies.values()] == [200] * 4
    return {heading: reply.text for heading, reply in replies.items()}


@WHICH_FILES
def test_t3_and_t4_the_four_sign_in_pages(make_settings, strict, files):
    for name in files:
        put_logo(name)
    picture = f"<img src='{logo_image(CODEVISION_LOGO)}' alt='CodeVision'>"
    brand = picture if CODEVISION_LOGO in files else "<b>CODEVISION</b>"
    bar = f"<header class='bar'><img src='{logo_image(UOB_LOGO)}' alt='UOB'></header>"

    for heading, page in four_pages(make_settings()).items():
        # Brand, then "Developer Assistant", then the page's own heading.
        assert (f"<main class='card'><div class='brand'>{brand}Developer Assistant</div>"
                f"<h1>{heading}</h1>") in page
        assert page.count("<img") == len(files)
        assert (f"<body class='barred'>{bar}<main" in page) == (UOB_LOGO in files)
        assert ("<body><main" in page) == (UOB_LOGO not in files)
        assert "Interim sign-in" not in page and "single sign-on" not in page  # T4
        assert "Modernizing Legacy Code" not in page  # C2


def test_the_flows_work_with_logos(make_settings, strict):
    put_logo(CODEVISION_LOGO)
    put_logo(UOB_LOGO)
    settings = make_settings()
    make_account(settings)
    client = make_server(settings).test_client()

    assert sign_in(client).headers["Location"] == "/"
    new = "brand new password"
    done = client.post("/change-password", data={
        "token": token_of(client, "/change-password"), "current": GOOD, "new": new, "confirm": new})
    assert done.headers["Location"] == "/"
    assert da_accounts.check_sign_in(settings, "DEV001", new).ok


def test_t6_the_logos_need_no_second_request(make_settings, strict):
    put_logo(CODEVISION_LOGO)
    put_logo(UOB_LOGO)

    page = make_server(make_settings()).test_client().get("/login").text

    sources = re.findall(r"src='([^']*)'", page)
    assert sources == [logo_image(UOB_LOGO), logo_image(CODEVISION_LOGO)]
    assert da_sign_in.OPEN_PATHS == ("/login", "/request-account", "/logout", "/favicon.ico")
