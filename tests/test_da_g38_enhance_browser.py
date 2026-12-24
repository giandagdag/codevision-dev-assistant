"""G38 step 4 (T6, G38-4): the agent card of Enhance in a real browser at 1366 px. Skipped when
Playwright or its browser is missing."""

import threading

import pytest
from werkzeug.serving import make_server

from agents import da_enhance_flow as enhance
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from tests.da_admin_live import expect
from tests.da_g31_demo import demo_texts
from tests.da_g38_enhance import (  # noqa: F401  (harbour is a fixture)
    AGENT_FILES,
    CHECK_FLOW,
    CHECK_STEP,
    harbour,
)
from web import da_home_web_server as server_module

CARD = ".da-agent-card"


@pytest.fixture
def base_url(harbour, monkeypatch):  # noqa: F811
    for module in (cb, server_module):
        monkeypatch.setattr(module, "get_settings", lambda: harbour.settings)
    server = make_server("127.0.0.1", 0, server_module.create_app().server, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()


def open_request(make_live_page, url: str, request_id: str):
    page = make_live_page("about:blank")
    page.set_viewport_size({"width": 1366, "height": 768})
    errors: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{url}?request={request_id}")
    return page, errors


def test_t6_one_tick_for_a_file_in_two_cards_and_it_is_saved_once(
    make_live_page, harbour, base_url  # noqa: F811
):
    view = harbour.find("answer writer and rate check")
    page, errors = open_request(make_live_page, base_url, view.request_id)
    expect(page.locator(CARD)).to_have_count(2)
    shared = page.locator(f"input[type=checkbox][value='{CHECK_STEP}']")
    expect(shared).to_have_count(2)
    expect(page.locator(CARD).locator("input:checked")).to_have_count(1)  # only the best match

    shared.nth(1).check()
    expect(shared.nth(0)).to_be_checked()
    shared.nth(0).uncheck()
    expect(shared.nth(1)).not_to_be_checked()
    shared.nth(0).check()
    page.get_by_label(f"{CHECK_STEP}: capability").first.click()
    page.get_by_role("option", name="Rates").click()
    for path in [c.path for c in view.candidates if c.best_match]:
        page.locator(f"input[value='{path}']").first.uncheck()
    page.get_by_role("button", name="Yes, these are the programs").click()

    expect(page.get_by_text("Confirmed program", exact=True)).to_be_visible()
    done = enhance.get_enhance_view(harbour.settings, view.request_id)
    assert [t.path for t in done.targets] == [CHECK_STEP]
    expect(page.locator(CARD)).to_have_count(0)
    assert errors == []


def test_a_card_with_five_files_in_no_capability_fits_at_1366(
    make_live_page, harbour, base_url, tmp_path  # noqa: F811
):
    texts, more = demo_texts(), [f"src/harbour_steps/rate/step_extra_{n}.py" for n in range(4)]
    for path in more:
        texts[CHECK_FLOW] += f"\nfrom harbour_steps.rate import {path[23:-3]}\n"
    harbour.save_agents(texts | dict.fromkeys(more, "x = 1\n"))
    harbour.save_pieces([*AGENT_FILES, *more])
    view = harbour.find("RATE_CHECK")
    page, errors = open_request(make_live_page, base_url, view.request_id)

    card = page.locator(CARD)
    expect(card.locator("input[type=checkbox]")).to_have_count(6)
    outer = card.bounding_box()
    for number in range(6):  # every label stays inside the card
        label = card.locator("label").nth(number).bounding_box()
        assert label["x"] + label["width"] <= outer["x"] + outer["width"] + 1
    for path in [CHECK_STEP, *more]:  # one dropdown for each file in no capability
        expect(page.get_by_role("textbox", name=f"{path}: capability")).to_have_count(1)
    assert page.evaluate("document.documentElement.scrollWidth") <= 1366
    page.screenshot(path=str(tmp_path / "card.png"))
    page.get_by_role("button", name="Yes, these are the programs").scroll_into_view_if_needed()
    page.screenshot(path=str(tmp_path / "caps.png"))
    assert errors == []
