"""G15 L1: open the two states the work test showed looping (Restore picker with an untested edit;
a passing check run with one open Must fix), leave the page alone 20 s, and record page errors,
console errors and how often `show_page` ran. Skipped when Playwright or its browser is missing."""

import threading

import pytest
from werkzeug.serving import make_server

from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from tests import da_old_shapes as shapes
from web import da_home_web_server as server_module

pytestmark = pytest.mark.usefixtures("published_rulebook")

ADMIN = "admin-0001"
WATCH_SECONDS = 20


@pytest.fixture
def live(make_settings, monkeypatch):
    settings = make_settings(admin_ids=(ADMIN,), developer_id=ADMIN)
    for module in (cb, server_module):
        monkeypatch.setattr(module, "get_settings", lambda: settings)
    return settings, monkeypatch


def _server():
    server = make_server("127.0.0.1", 0, server_module.create_app().server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def record(make_live_page, request_id: str, base: str) -> dict:
    page = make_live_page(base + f"?request={request_id}")
    errors, consoles = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda m: consoles.append(m.text) if m.type == "error" else None)
    page.wait_for_function(
        "() => !document.body.innerText.includes('Opening...')", timeout=15000
    )
    start = cb.SHOW_PAGE_CALLS
    page.wait_for_timeout(WATCH_SECONDS * 1000)
    return {"calls": cb.SHOW_PAGE_CALLS - start, "errors": errors, "console": consoles}


def test_g15_l1_restore_picker_with_untested_edits(make_live_page, live):
    settings, _ = live
    request_id, _folder = shapes.restore_picker_with_untested_edits(settings)
    server = _server()
    try:
        seen = record(make_live_page, request_id, f"http://127.0.0.1:{server.server_port}/")
    finally:
        server.shutdown()
    # Cause (step 3): `bg=None` on the unchanged side-by-side cells (da_refine_panels.py:119, and
    # the draft box at :80) reaches Mantine as null: "Failed to parse color". Step 4 flips this
    # line to `assert seen["console"] == []`.
    assert any("Failed to parse color" in line for line in seen["console"]), seen
    assert seen["calls"] <= 1, seen


def test_g15_l1_passing_check_with_a_must_fix(make_live_page, live):
    settings, monkeypatch = live
    request_id, _folder = shapes.passing_check_with_a_must_fix(settings, monkeypatch)
    server = _server()
    try:
        seen = record(make_live_page, request_id, f"http://127.0.0.1:{server.server_port}/")
    finally:
        server.shutdown()
    assert seen["calls"] <= 1, seen
