"""Fix G34 T8 and C4 in a real browser, with made-up grey logos."""

import threading

import pytest
from werkzeug.serving import make_server

from agents import da_accounts, da_current_user
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from tests.da_brand_files import grey_png, put_logo
from tests.da_browser import wait_page_ready
from web import da_home_web_server as server_module
from web.da_brand import CODEVISION_LOGO, UOB_LOGO

pytestmark = pytest.mark.usefixtures("published_rulebook")

GOOD = "correct horse battery"
HEADER = ".mantine-AppShell-header"


@pytest.fixture
def base(make_settings, monkeypatch, tmp_path):
    """The real app with the sign-in on, both logos, and one account."""
    monkeypatch.setattr(da_current_user, "SIGN_IN_OFF_FOR_TESTS", False)
    monkeypatch.setenv("DA_CODE_INDEX_DIR", str(tmp_path / "index"))
    put_logo(CODEVISION_LOGO)
    put_logo(UOB_LOGO)
    settings = make_settings()
    for module in (cb, server_module):
        monkeypatch.setattr(module, "get_settings", lambda: settings)
    da_accounts.request_account(settings, "DEV001", "Dee Long Name Of Two", "dev@uobgroup.com",
                                GOOD, GOOD)
    da_accounts.approve(settings, "DEV001", "ADM001")
    server = make_server("127.0.0.1", 0, server_module.create_app().server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def box(page, selector: str) -> dict:
    return page.locator(selector).first.bounding_box()


@pytest.mark.parametrize("width", [1366, 1920])
def test_t8_the_header_is_one_line_and_the_menu_opens(make_live_page, base, width):
    page = make_live_page(f"{base}/login")
    page.set_viewport_size({"width": width, "height": 768})
    page.fill("#lan_id", "DEV001")
    page.fill("#password", GOOD)
    page.click("button.main")
    wait_page_ready(page, f"{HEADER} img[alt='UOB']")

    items = [box(page, f"{HEADER} {part}") for part in (
        "img[alt='CodeVision']", "p:text-is('Developer Assistant')", "button",
        "[role='separator']", "img[alt='UOB']")]
    assert box(page, HEADER)["height"] == 60
    for item in items:  # inside the 60 px line, and really drawn
        assert item["height"] > 0 and item["y"] >= 0 and item["y"] + item["height"] <= 60
    for left, right in zip(items, items[1:], strict=False):  # in this order, no overlap
        assert left["x"] + left["width"] < right["x"]
    assert items[0]["height"] == 32 and items[4]["height"] == 28
    assert items[0]["width"] == 128  # 160 x 40 at 32 px high: its own proportions
    assert items[4]["x"] + items[4]["width"] == pytest.approx(width - 16, abs=1)  # far right

    page.click(f"{HEADER} button")
    page.wait_for_selector("text=Change password")
    assert page.locator("button:text-is('Sign out')").is_visible()


@pytest.mark.parametrize("width, height", [(1366, 768), (1366, 300), (360, 300)])
def test_c4_the_bar_never_covers_the_card_and_the_page_scrolls(
    make_live_page, base, width, height
):
    page = make_live_page(f"{base}/request-account")
    page.set_viewport_size({"width": width, "height": height})

    bar, card = box(page, ".bar"), box(page, ".card")
    assert (bar["y"], bar["height"], bar["width"]) == (0, 60, page.evaluate(
        "document.documentElement.clientWidth"))
    assert card["y"] >= 60
    middle = card["x"] + card["width"] / 2
    assert middle == pytest.approx(bar["width"] / 2, abs=1)
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    end = box(page, ".card")
    assert end["y"] + end["height"] <= height  # the end of the card can be reached


def test_a_very_wide_logo_stays_inside_the_card_and_keeps_its_shape(make_live_page, base):
    put_logo(CODEVISION_LOGO, grey_png(2000, 40))
    page = make_live_page(f"{base}/login")

    picture, field = box(page, ".brand img"), box(page, ".card form")
    assert picture["x"] >= field["x"] and picture["width"] <= field["width"]
    fit = page.eval_on_selector(".brand img", "image => getComputedStyle(image).objectFit")
    assert fit == "contain"
