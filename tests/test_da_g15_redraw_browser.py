"""Fix G15 L4 (G15-3): the standing redraw guard.

Every request of the old-data pack, plus the Restore picker with an untested edit and the passing
check run with one Must fix, is opened in a real browser and left alone for 20 s. All pages are
open together, so the watch is 20 s once, not once per page. `show_page` may run at most once per
page (the first draw, already done before the watch starts, so in fact zero more), no page shows
"Opening..." again and no page error is raised. Skipped when Playwright or its browser is missing.
"""

import threading

import pytest
from werkzeug.serving import make_server

from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from tests import da_old_shapes as shapes
from web import da_home_web_server as server_module

pytestmark = pytest.mark.usefixtures("published_rulebook")

ADMIN = "admin-0001"
WATCH_SECONDS = 20


def test_g15_l4_no_request_state_redraws_on_its_own(make_live_page, make_settings, monkeypatch):
    settings = make_settings(admin_ids=(ADMIN,), developer_id=ADMIN)
    for module in (cb, server_module):
        monkeypatch.setattr(module, "get_settings", lambda: settings)
    pack = shapes.build_old_data_pack(settings)
    pack["restore_picker"] = shapes.restore_picker_with_untested_edits(settings)[0]
    pack["passing_must_fix"] = shapes.passing_check_with_a_must_fix(settings, monkeypatch)[0]
    server = make_server("127.0.0.1", 0, server_module.create_app().server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}/"
    errors: list[str] = []
    pages = {}
    try:
        for label, request_id in pack.items():
            page = make_live_page(base + f"?request={request_id}")
            page.on("pageerror", lambda error, label=label: errors.append(f"{label}: {error}"))
            pages[label] = page
        for page in pages.values():
            page.wait_for_function(
                "() => !document.body.innerText.includes('Opening...')", timeout=30000
            )
        start = cb.SHOW_PAGE_CALLS
        next(iter(pages.values())).wait_for_timeout(WATCH_SECONDS * 1000)
        extra = cb.SHOW_PAGE_CALLS - start
        reopened = [
            label for label, page in pages.items()
            if "Opening..." in page.inner_text("body")
        ]
    finally:
        server.shutdown()
    assert errors == []
    assert reopened == []
    assert extra == 0, f"show_page ran {extra} more times while {len(pages)} pages sat idle"
