"""Fix G7 (G7-12), edited for Fix G17 A2: the design options are in the question card, with the full
text of a long option under its label (no hover or keyboard-focus step any more; the unit test
`test_the_card_draws_title_full_text_and_waits_for_a_pick` proves the long text).

Skipped, not failed, when Playwright or its browser is missing."""

import threading

import pytest
from werkzeug.serving import make_server

from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from tests import da_play
from web import da_home_web_server as server_module

pytestmark = pytest.mark.usefixtures("published_rulebook")

OPTION = "Existing upload screen"


@pytest.fixture
def live(make_settings, monkeypatch):
    settings = make_settings()
    monkeypatch.setattr(cb, "get_settings", lambda: settings)
    monkeypatch.setattr(server_module, "get_settings", lambda: settings)
    view = da_play.to_checkpoint(settings)
    app = server_module.create_app()
    server = make_server("127.0.0.1", 0, app.server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/?request={view.request.request_id}"
    server.shutdown()


def test_the_design_options_show_in_the_question_card(make_live_page, live):
    page = make_live_page(live)
    page.get_by_role("button", name="Proceed with this understanding", exact=True).click(
        timeout=15000
    )
    page.get_by_role("button").filter(has_text="Findings look right").click(timeout=20000)

    page.get_by_role("radio", name=OPTION).wait_for(timeout=30000)

    page.get_by_text("Question 1 of 1").wait_for(state="visible", timeout=5000)
