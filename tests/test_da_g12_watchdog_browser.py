"""G12-5 (P3): a page stuck on "Opening..." says so after 15 seconds.
Skipped when Playwright is missing."""

import threading

import pytest
from werkzeug.serving import make_server

from callbacks.screen_callbacks import da_admin_page_callbacks as admin_cb
from callbacks.screen_callbacks.da_developer_assistant_page_callbacks import OPENING_STUCK_TEXT
from web import da_home_web_server as server_module

pytestmark = pytest.mark.usefixtures("published_rulebook")


@pytest.fixture
def base(make_settings, monkeypatch):
    settings = make_settings(admin_ids=("admin-0001",), developer_id="admin-0001")
    monkeypatch.setattr(admin_cb, "get_admin_settings", lambda: settings)
    monkeypatch.setattr(server_module, "get_settings", lambda: settings)
    server = make_server("127.0.0.1", 0, server_module.create_app().server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()


def test_g12_5_slow_server_shows_the_still_opening_message(make_live_page, base):
    page = make_live_page("about:blank")
    page.clock.install()  # fake timers so the test does not wait 15 real seconds
    # The server never answers a callback: the page can only show the clientside "Opening...".
    page.route("**/_dash-update-component", lambda route: None)
    page.goto(base)
    page.get_by_text("Opening...").wait_for(timeout=10000)
    page.clock.fast_forward(16000)
    page.get_by_text(OPENING_STUCK_TEXT).wait_for(timeout=5000)
