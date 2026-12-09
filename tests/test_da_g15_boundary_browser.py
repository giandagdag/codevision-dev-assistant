"""Fix G15 L3 (G15-2, browser half): a part that throws in the browser shows the DA-E message.

A fake part (`Thrower`) is drawn in the request page content in a real browser. Only that part is
replaced by the DA-E text; the home shell and the good block next to it stay, the browser page is
not reloaded (a marker set on the window survives), the address is not reverted and `show_page`
ran once (Dash's own boundary would revert the address and redraw the page).
"""

import threading

import dash_mantine_components as dmc
import pytest
from werkzeug.serving import make_server

from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from web import da_home_web_server as server_module
from web.da_part_boundary import PartBoundary, Thrower

pytestmark = pytest.mark.usefixtures("published_rulebook")

ERROR_SELECTOR = "[data-da-part-error]"


def test_boundary_component_is_a_plain_wrapper():
    box = PartBoundary([dmc.Text("x")], id="b")
    assert box.to_plotly_json()["namespace"] == "da_part_boundary"
    assert Thrower().to_plotly_json()["type"] == "Thrower"


def _open_with_part(make_live_page, make_settings, monkeypatch, parts):
    settings = make_settings()
    for module in (cb, server_module):
        monkeypatch.setattr(module, "get_settings", lambda: settings)
    monkeypatch.setattr(cb, "show_page", lambda *_: parts)
    server = make_server("127.0.0.1", 0, server_module.create_app().server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    page = make_live_page(f"http://127.0.0.1:{server.server_port}/?request=anything")
    return server, page


def test_a_part_that_throws_in_the_browser_shows_the_da_e_message(
    make_live_page, make_settings, monkeypatch
):
    server, page = _open_with_part(
        make_live_page, make_settings, monkeypatch,
        [dmc.Text("Sibling stays"), Thrower(), dmc.Text("Last block stays")],
    )
    errors: list[str] = []
    try:
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.evaluate("window.__marker = 'still here'")
        page.wait_for_selector(ERROR_SELECTOR, timeout=30000)
        before = cb.SHOW_PAGE_CALLS
        page.wait_for_timeout(5000)
        body = page.inner_text("body")
        assert page.locator(ERROR_SELECTOR).count() == 1
        assert "DA-E-" in page.inner_text(ERROR_SELECTOR)
        assert "{code}" not in body
        assert "Sibling stays" in body and "Last block stays" in body
        assert "Developer Assistant" in body  # the home shell
        assert page.evaluate("window.__marker") == "still here"  # no reload
        assert page.url.endswith("?request=anything")  # the address was not reverted
        assert cb.SHOW_PAGE_CALLS == before  # no redraw
    finally:
        server.shutdown()
    assert errors == []
