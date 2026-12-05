"""G12-6 (R3): click paths on the old-data pack, in a real browser. Home -> an old request -> Admin
-> Developer Assistant -> Start a change request must show the Understand page, never a stuck
"Opening...". Skipped, not failed, when Playwright or its browser is missing."""

import threading

import pytest
from werkzeug.serving import make_server

from callbacks.screen_callbacks import da_admin_page_callbacks as admin_cb
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from tests.da_old_shapes import build_old_data_pack
from web import da_home_web_server as server_module

pytestmark = pytest.mark.usefixtures("published_rulebook")

ADMIN = "admin-0001"


@pytest.fixture
def live(make_settings, monkeypatch):
    settings = make_settings(admin_ids=(ADMIN,), developer_id=ADMIN)
    for module, name in ((cb, "get_settings"), (server_module, "get_settings"),
                         (admin_cb, "get_admin_settings")):
        monkeypatch.setattr(module, name, lambda: settings)
    pack = build_old_data_pack(settings)
    server = make_server("127.0.0.1", 0, server_module.create_app().server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/", pack
    server.shutdown()


@pytest.mark.parametrize("label", ["long_snippets", "missing_kind", "plain_options"])
def test_g12_6_home_old_request_admin_home_start(make_live_page, live, label):
    base, pack = live
    request_id = pack[label]
    page = make_live_page(base)
    page.locator(f"a[href='?request={request_id}']").first.click(timeout=15000)
    # The Home list also shows the request ID, so wait for "Opening..." to go (R2: within 5 s),
    # not for the ID: checking straight after the click raced the page draw (flaky in 1 of 3 runs).
    page.wait_for_function(
        "() => !document.body.innerText.includes('Opening...')", timeout=5000
    )
    page.get_by_text(request_id).first.wait_for(timeout=15000)
    page.locator("#da-admin-menu").click()
    page.get_by_role("tab", name="Overview", exact=True).wait_for(timeout=15000)
    page.locator("#da-dev-menu").click()
    page.locator("#da-start-card").click(timeout=10000)
    page.locator("#da-text").wait_for(timeout=10000)  # the Understand page
    assert "Opening..." not in page.locator("#da-page-content").inner_text()
