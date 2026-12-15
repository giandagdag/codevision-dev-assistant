"""G12 F2 (R3): the W4-1 click orders of the spec (section 1) on the old-data pack, in a real
browser, plus Inbox -> old request and the capability map page. Every time a click lands on a
page, the test waits for "Opening..." to go (G21 B1: up to 45 s; the stuck-page rule is
pinned by test_da_g12_watchdog_browser) before it checks anything else.
Skipped, not failed, when Playwright or its browser is missing."""

import threading

import pytest
from werkzeug.serving import make_server

from callbacks.screen_callbacks import da_admin_page_callbacks as admin_cb
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from callbacks.screen_callbacks import da_inbox_page_callbacks as inbox_cb
from layouts.da_capability_map_view import MAP_PATH, MAP_SHELL_ID
from tests.da_browser import wait_page_ready
from tests.da_old_shapes import build_old_data_pack, open_escalation
from web import da_home_web_server as server_module

pytestmark = pytest.mark.usefixtures("published_rulebook")

USER = "admin-0001"  # an Admin and a senior, so Admin and Inbox both open


@pytest.fixture
def live(make_settings, monkeypatch):
    settings = make_settings(admin_ids=(USER,), senior_ids=(USER,), developer_id=USER)
    for module, name in ((cb, "get_settings"), (server_module, "get_settings"),
                         (admin_cb, "get_admin_settings"), (inbox_cb, "get_inbox_settings")):
        monkeypatch.setattr(module, name, lambda: settings)
    pack = build_old_data_pack(settings)
    server = make_server("127.0.0.1", 0, server_module.create_app().server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", pack, settings
    server.shutdown()


def opening_gone(page):
    wait_page_ready(page)  # G21 B1: the shared wait (45 s on a slow runner)


def start(page):
    # 30 s: on a loaded CI runner a slow-server draw (0.5 s each, queued) outlasted 10 s once
    try:
        page.locator("#da-start-card").click(timeout=30000)
    except Exception as error:  # CI-1: show the page, the log had only the timeout
        body = page.locator("body").inner_text()[:300].replace("\n", " | ")
        raise AssertionError(f"start card not clickable at {page.url}; page: {body}") from error
    page.locator("#da-text").wait_for(timeout=30000)  # the Understand page
    opening_gone(page)


def home_from_admin(page):
    page.locator("#da-dev-menu").click()
    page.locator("#da-start-card").wait_for(timeout=10000)
    opening_gone(page)


def admin_tab(page, name):
    page.get_by_role("tab", name=name, exact=True).click(timeout=15000)
    page.get_by_role("tab", name=name, exact=True).wait_for(timeout=15000)


def test_f2_home_then_start(make_live_page, live):
    page = make_live_page(live[0])
    start(page)


def test_f2_start_home_start(make_live_page, live):
    page = make_live_page(live[0])
    start(page)
    page.locator("#da-home-link").click(timeout=10000)
    page.locator("#da-start-card").wait_for(timeout=10000)
    start(page)


def test_f2_home_admin_tabs_then_developer_assistant_then_start(make_live_page, live):
    page = make_live_page(live[0])
    page.locator("#da-admin-menu").click()
    for name in ("Coding standards", "Project charter", "Overview", "Build and test"):
        admin_tab(page, name)
    home_from_admin(page)
    start(page)


def test_f2_old_request_admin_coding_standards_developer_assistant_start(make_live_page, live):
    base, pack, _ = live
    page = make_live_page(f"{base}/?request={pack['long_snippets']}")
    page.get_by_text(pack["long_snippets"]).first.wait_for(timeout=15000)
    opening_gone(page)
    page.locator("#da-admin-menu").click()
    admin_tab(page, "Coding standards")
    home_from_admin(page)
    start(page)


def test_f2_after_a_request_page_that_cannot_be_drawn_home_then_start(
    make_live_page, live, monkeypatch
):
    base, pack, _ = live
    real_draw = cb._draw_page

    def crash(search, refresh):  # a draw error, as W4-2 caused on an old request
        raise RuntimeError("made-up draw error")

    monkeypatch.setattr(cb, "_draw_page", crash)
    page = make_live_page(f"{base}/?request={pack['long_snippets']}")
    page.get_by_text("could not be drawn").wait_for(timeout=15000)
    opening_gone(page)
    monkeypatch.setattr(cb, "_draw_page", real_draw)
    page.locator("#da-back-home").click(timeout=15000)
    page.locator("#da-start-card").wait_for(timeout=10000)
    start(page)


@pytest.mark.parametrize("label", ["long_snippets", "missing_kind", "plain_options"])
def test_f2_inbox_then_old_request(make_live_page, live, label):
    base, pack, settings = live
    escalation_id = open_escalation(settings, pack[label])
    page = make_live_page(f"{base}/")
    page.locator("#da-inbox-menu").click(timeout=15000)
    page.locator(f"a[href*='escalation={escalation_id}']").first.click(timeout=15000)
    page.get_by_text(f"{pack[label]}: ").first.wait_for(timeout=15000)  # the action bar
    opening_gone(page)
    assert "could not be drawn" not in page.locator("body").inner_text()


@pytest.mark.parametrize("delay", [0.5, 2])
def test_f2_slow_server_fast_clicks_home_admin_home_start(make_live_page, live, monkeypatch, delay):
    """W4-1 order: every page draw takes `delay` seconds and the clicks come fast."""
    import time

    real_show = cb.show_page

    def slow(search, refresh, pathname=None):
        time.sleep(delay)
        return real_show(search, refresh, pathname)

    monkeypatch.setattr(cb, "show_page", slow)
    server = make_server("127.0.0.1", 0, server_module.create_app().server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        page = make_live_page(f"http://127.0.0.1:{server.server_port}/")
        page.locator("#da-admin-menu").click(timeout=20000)
        page.locator("#da-dev-menu").click(timeout=20000)  # no wait: a fast second click
        start(page)
    finally:
        server.shutdown()


def test_f2_the_capability_map_page_opens(make_live_page, live):
    page = make_live_page(f"{live[0]}{MAP_PATH}")
    page.locator(f"#{MAP_SHELL_ID}").wait_for(timeout=15000)
    opening_gone(page)
    assert "could not be drawn" not in page.locator("body").inner_text()
