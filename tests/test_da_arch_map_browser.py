"""Upgrade I step 4 (UI-1, UI-11): the charter map in a real browser. Skipped, not failed, when
Playwright or its browser is missing, with the text "NOT proven: ..." from tests/da_browser.py."""

import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from werkzeug.serving import make_server

from callbacks.screen_callbacks import da_admin_page_callbacks as admin_cb
from layouts.da_admin_page import ADMIN_PATH, MAP_FRAME_ID
from styles.da_admin_styles import CARD_CLASS
from web import da_charter_map_route as route
from web import da_home_web_server as server_module

pytestmark = pytest.mark.usefixtures("published_rulebook")

ADMIN = "admin-0001"
DEMO = Path(__file__).parent.parent / "src" / "data" / "da_arch_demo" / "harbour_loans.svg"


@pytest.fixture
def base(make_settings, monkeypatch):
    settings = make_settings(admin_ids=(ADMIN,), developer_id=ADMIN)
    monkeypatch.setattr(admin_cb, "get_admin_settings", lambda: settings)
    monkeypatch.setattr(server_module, "get_settings", lambda: settings)
    monkeypatch.setattr(route, "load_settings", lambda: SimpleNamespace(db_path=settings.db_path))
    server = make_server("127.0.0.1", 0, server_module.create_app().server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}{ADMIN_PATH}?tab=charter"
    server.shutdown()


def upload_the_demo(page) -> None:
    page.get_by_role("button", name="Edit").first.click()
    page.locator("input[type=file]").wait_for(state="attached", timeout=10000)
    page.locator("input[type=file]").set_input_files(str(DEMO))
    page.get_by_text("press Save to keep it").wait_for(timeout=5000)
    page.get_by_label("Change note (required)").fill("Added the demo map")
    page.get_by_role("button", name="Save").first.click()
    page.locator(f"#{MAP_FRAME_ID}").wait_for(timeout=10000)


def test_ui_1_the_demo_map_runs_inside_a_sandbox(make_live_page, base):
    page = make_live_page(base)
    page.get_by_role("tab", name="Project charter", exact=True).wait_for(timeout=15000)
    upload_the_demo(page)

    frame_tag = page.locator(f"#{MAP_FRAME_ID}")
    assert frame_tag.get_attribute("sandbox") == "allow-scripts"
    frame = page.frame_locator(f"#{MAP_FRAME_ID}")
    dot = frame.locator("circle")
    dot.wait_for(timeout=10000)
    # Scroll first: the browser pauses SVG animation in an off-screen frame, so the dot sat at 20.
    frame_tag.evaluate("e => e.scrollIntoView({block: 'center'})")  # clear of the fixed header
    moved = False
    first = float(dot.evaluate("e => e.cx.animVal.value"))
    for _ in range(10):  # poll up to ~5 s instead of one fixed wait
        page.wait_for_timeout(500)
        if float(dot.evaluate("e => e.cx.animVal.value")) != first:
            moved = True
            break
    assert moved  # its animation runs
    card = frame.locator("#card")
    assert card.evaluate("e => getComputedStyle(e).display") == "none"
    frame.locator("#service").click()  # its own script runs: a click shows the card
    assert card.evaluate("e => getComputedStyle(e).display") == "block"
    # the sandbox has no origin: the browser either refuses the read or gives an empty text
    inside = page.frames[-1]
    read_cookie = "(() => { try { return document.cookie } catch (e) { return '' } })()"
    assert inside.evaluate(read_cookie) == ""


@pytest.mark.parametrize("width", [1366, 1920])
def test_ui_11_charter_layout_with_the_new_sections_full_width(make_live_page, base, width):
    page = make_live_page(base)
    page.set_viewport_size({"width": width, "height": 900})
    page.get_by_role("tab", name="Project charter", exact=True).wait_for(timeout=15000)
    page.get_by_text("Architecture map", exact=True).first.wait_for(timeout=10000)
    page.get_by_text("Architecture rules", exact=True).first.wait_for(timeout=10000)

    def card_width(title: str) -> float:
        card = page.get_by_text(title, exact=True).first.locator(
            f"xpath=ancestor::div[contains(@class,'{CARD_CLASS}')][1]"
        )
        return card.bounding_box()["width"]

    purpose = card_width("Purpose")
    assert abs(card_width("Architecture map") - purpose) < 2
    assert abs(card_width("Architecture rules") - purpose) < 2
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
