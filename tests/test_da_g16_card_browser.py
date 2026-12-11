"""G16 in a real browser: the card sits in the chat slot with no modal (G16-1) and keeps its
height sensible (G16-6). Skipped, not failed, when Playwright or its browser is missing."""

import os

import pytest

from agents import da_rule_check_agent as rule_agent
from agents import da_understand_flow as flow
from tests import da_play
from tests.test_da_g9_inbox_browser import (  # noqa: F401  (fixtures and the fake gap client)
    WAIT_MS,
    GapClient,
    serve,
    settings,
)

pytestmark = pytest.mark.usefixtures("published_rulebook")

# Back/Next are inside the page's visible area; the card is inside the chat column.
BOX_JS = """(id) => {
    const r = document.getElementById(id).getBoundingClientRect();
    return {top: r.top, bottom: r.bottom, height: r.height};
}"""
CARD_JS = """() => {
    const card = document.getElementById('da-question-modal');
    const chat = card.parentElement.parentElement;
    return {card: card.getBoundingClientRect().height, chat: chat.getBoundingClientRect().height,
            content: card.scrollHeight, chatBottom: chat.getBoundingClientRect().bottom,
            scrolls: card.scrollHeight > card.clientHeight + 1};
}"""
MORE_OPTIONS_JS = """() => {
    const radio = document.querySelector('#da-question-modal input[type=radio]');
    const first = radio.closest('.mantine-Radio-root');
    const stack = first.parentElement;
    for (let i = 0; i < 5; i++) { stack.appendChild(first.cloneNode(true)); }
}"""


def _open_card(make_live_page, settings, serve, monkeypatch):  # noqa: F811
    monkeypatch.setattr(rule_agent, "get_understand_client", lambda *args, **kwargs: GapClient())
    request_id = da_play.to_checkpoint(settings).request.request_id
    page = make_live_page(f"{serve()}/?request={request_id}")
    page.set_viewport_size({"width": 1366, "height": 768})
    page.get_by_role("button", name=flow.PROCEED_OPTION, exact=True).click(timeout=WAIT_MS)
    page.get_by_text("Question 1 of 1").wait_for(timeout=WAIT_MS)
    return page


def test_g16_1_the_card_replaces_the_message_box_and_there_is_no_modal(
    make_live_page, settings, serve, monkeypatch  # noqa: F811
):
    page = _open_card(make_live_page, settings, serve, monkeypatch)

    modal = ".mantine-Modal-content:visible, .mantine-Modal-overlay:visible"
    assert page.locator(modal).count() == 0
    assert page.locator("#da-text").is_hidden() and page.locator("#da-send").is_hidden()
    assert page.locator("#da-question-modal").is_visible()


def test_g16_6_the_card_stays_within_75_percent_and_scrolls_inside_itself(
    make_live_page, settings, serve, monkeypatch  # noqa: F811
):
    page = _open_card(make_live_page, settings, serve, monkeypatch)
    page.get_by_role("radio", name="Not needed").check()
    page.get_by_label("Your reason (at least 10 characters)").wait_for(timeout=WAIT_MS)

    four = page.evaluate(CARD_JS)
    assert four["card"] <= four["chat"] * 0.75 + 1  # C4 (Gian, #143): at most 75% of the chat box
    assert not four["scrolls"]  # G16-6: 4 options and the reason box fit with no inner scroll

    page.evaluate(MORE_OPTIONS_JS)  # 9 options
    nine = page.evaluate(CARD_JS)
    next_box = page.evaluate(BOX_JS, "da-question-next")
    back_box = page.evaluate(BOX_JS, "da-question-back")
    assert nine["card"] <= nine["chat"] * 0.75 + 1 and nine["scrolls"]
    # Back and Next stay visible inside the chat box (sticky footer)
    assert next_box["bottom"] <= nine["chatBottom"] and back_box["bottom"] <= nine["chatBottom"]


def test_g16_6_the_chat_bottom_is_within_768_px_at_1366_x_768(
    make_live_page, settings, serve, monkeypatch  # noqa: F811
):
    page = _open_card(make_live_page, settings, serve, monkeypatch)
    assert page.evaluate(CARD_JS)["chatBottom"] <= 768


def test_g16_7_number_keys_pick_an_option_and_the_focus_starts_on_the_options(
    make_live_page, settings, serve, monkeypatch  # noqa: F811
):
    page = _open_card(make_live_page, settings, serve, monkeypatch)
    radios = page.locator("#da-question-modal input[type=radio]")
    page.wait_for_function("document.activeElement && document.activeElement.type === 'radio'")

    page.keyboard.press("2")
    assert radios.nth(1).is_checked()
    page.keyboard.press("1")
    assert radios.nth(0).is_checked()


def test_g16_11_the_draft_survives_tab_clicks_and_a_page_redraw(
    make_live_page, settings, serve, monkeypatch  # noqa: F811
):
    page = _open_card(make_live_page, settings, serve, monkeypatch)
    page.get_by_role("radio", name="Not needed").check()
    box = page.get_by_label("Your reason (at least 10 characters)")
    box.fill("a draft reason that is long enough")

    page.get_by_role("tab", name="Summary").click()  # the other tabs are still locked here
    assert page.locator("#da-question-modal").is_visible()

    # a redraw from the server (as a poll makes) builds the card again with the saved values
    page.evaluate("window.dash_clientside.set_props('da-refresh', {data: 99})")
    page.wait_for_timeout(1500)
    assert page.get_by_role("radio", name="Not needed").is_checked()
    assert page.get_by_label("Your reason (at least 10 characters)").input_value() == (
        "a draft reason that is long enough"
    )


def test_g16_11_a_draft_is_not_carried_into_another_request(
    make_live_page, settings, serve, monkeypatch  # noqa: F811
):
    page = _open_card(make_live_page, settings, serve, monkeypatch)
    page.get_by_role("radio", name="Not needed").check()
    page.get_by_label("Your reason (at least 10 characters)").fill("typed on the first request")
    page.wait_for_timeout(300)
    other = da_play.to_checkpoint(settings).request.request_id
    page.evaluate(
        "(id) => { history.pushState(null, '', '/?request=' + id);"
        " window.dispatchEvent(new PopStateEvent('popstate')); }",
        other,
    )
    page.get_by_role("button", name=flow.PROCEED_OPTION, exact=True).click(timeout=WAIT_MS)
    page.get_by_text("Question 1 of 1").wait_for(timeout=WAIT_MS)
    page.wait_for_timeout(2000)

    assert page.get_by_role("radio", name="Add the suggested criterion (Recommended)").is_checked()
    assert not page.get_by_role("radio", name="Not needed").is_checked()


SCROLL_JS = """() => {
    const card = document.getElementById('da-question-modal');
    const panel = Array.from(document.querySelectorAll('*')).find(e => {
        const s = getComputedStyle(e);
        return /auto|scroll/.test(s.overflowY) && e.scrollHeight > e.clientHeight + 20
            && !card.contains(e) && !e.contains(card) && e.getBoundingClientRect().left > 600;
    });
    if (!panel) { return null; }
    panel.scrollTop = 150;
    return panel.scrollTop;
}"""


def test_g16_12_tabs_and_the_right_panel_stay_usable_with_the_card_open(
    make_live_page, settings, serve, monkeypatch  # noqa: F811
):
    page = _open_card(make_live_page, settings, serve, monkeypatch)

    assert (page.evaluate(SCROLL_JS) or 0) > 0  # the right panel scrolls
    tabs = page.get_by_role("tab")
    enabled = [tabs.nth(i) for i in range(tabs.count()) if tabs.nth(i).is_enabled()]
    assert enabled  # at this step only Summary is open; the later tabs are locked
    for tab in enabled:  # every enabled tab opens and the card stays as it was
        tab.click()
        assert tab.get_attribute("aria-selected") == "true"
        assert page.locator("#da-question-modal").is_visible()
    # the step buttons live in the chat composer, which the card hides: none is clickable now
    assert page.get_by_role("button", name=flow.PROCEED_OPTION, exact=True).is_hidden()


def test_g16_9_an_open_card_left_alone_for_20_s_is_not_redrawn(
    make_live_page, settings, serve, monkeypatch  # noqa: F811
):
    from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb

    page = _open_card(make_live_page, settings, serve, monkeypatch)
    page.get_by_role("radio", name="Not needed").check()
    page.get_by_label("Your reason (at least 10 characters)").fill("a draft reason long enough")
    start = cb.SHOW_PAGE_CALLS
    page.wait_for_timeout(20000)

    assert cb.SHOW_PAGE_CALLS - start == 0
    assert "Opening..." not in page.inner_text("body")
    assert page.get_by_label("Your reason (at least 10 characters)").input_value() == (
        "a draft reason long enough"
    )


@pytest.mark.skipif(
    not os.path.exists("logs/da_shots.flag"), reason="create logs/da_shots.flag to refresh images"
)
def test_g16_screenshots_for_the_docs(
    make_live_page, settings, serve, monkeypatch  # noqa: F811
):
    page = _open_card(make_live_page, settings, serve, monkeypatch)
    for width, height in ((1366, 768), (1920, 1080)):
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_timeout(400)
        page.screenshot(path=f"docs/g16-card-{width}.png")


def test_g16_7_keys_do_nothing_in_the_text_box_and_enter_does_not_send(
    make_live_page, settings, serve, monkeypatch  # noqa: F811
):
    page = _open_card(make_live_page, settings, serve, monkeypatch)
    radios = page.locator("#da-question-modal input[type=radio]")
    page.get_by_role("radio", name="Not needed").check()
    box = page.get_by_label("Your reason (at least 10 characters)")
    box.wait_for(timeout=WAIT_MS)
    checked = [radios.nth(i).is_checked() for i in range(radios.count())]

    box.click()
    page.keyboard.type("1 and 2 then")
    page.keyboard.press("Enter")

    assert [radios.nth(i).is_checked() for i in range(radios.count())] == checked
    assert box.input_value().startswith("1 and 2 then")
    assert page.locator("#da-question-modal").is_visible()

