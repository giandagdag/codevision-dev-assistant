"""G16 in a real browser: the card sits in the chat slot with no modal (G16-1) and keeps its
height sensible (G16-6). Skipped, not failed, when Playwright or its browser is missing."""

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


def test_g16_6_the_card_stays_within_half_the_chat_and_scrolls_inside_itself(
    make_live_page, settings, serve, monkeypatch  # noqa: F811
):
    page = _open_card(make_live_page, settings, serve, monkeypatch)
    page.get_by_role("radio", name="Not needed").check()
    page.get_by_label("Your reason (at least 10 characters)").wait_for(timeout=WAIT_MS)

    four = page.evaluate(CARD_JS)
    assert four["card"] <= four["chat"] * 0.5 + 1  # C4: at most half of the chat box
    # WAITING #143: whether 4 options and the reason box must fit without scrolling inside the
    # card (G16-6) is open; the card keeps its own scroll either way.

    page.evaluate(MORE_OPTIONS_JS)  # 9 options
    nine = page.evaluate(CARD_JS)
    next_box = page.evaluate(BOX_JS, "da-question-next")
    assert nine["card"] <= nine["chat"] * 0.5 + 1 and nine["scrolls"]
    assert next_box["bottom"] <= nine["chatBottom"]  # Back/Next stay inside the chat box

