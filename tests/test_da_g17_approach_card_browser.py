"""G17 in a real browser: the design questions show in the card, Next waits for a pick, and Finish
moves the request on (G17-1, G17-3, G17-4). Skipped, not failed, when Playwright is missing."""

import pytest

from tests.da_approach_play import discovery_confirmed_id, proposed
from tests.test_da_g9_inbox_browser import WAIT_MS, serve, settings  # noqa: F401

pytestmark = pytest.mark.usefixtures("published_rulebook")

SECOND = {
    "question": "Which sheets are read?",
    "impact": "Decides whether hidden sheets are read.",
    "options": ["Visible sheets only", "All sheets"],
}


def test_g17_card_walks_through_the_design_questions_and_finishes(
    make_live_page, settings, serve  # noqa: F811
):
    request_id = discovery_confirmed_id(settings)
    proposed(settings, request_id, lambda data: data["design_choices"].append(SECOND))
    page = make_live_page(f"{serve()}/?request={request_id}")
    page.get_by_text("Question 1 of 2").wait_for(timeout=WAIT_MS)

    assert page.locator("#da-text").is_hidden()  # the card replaces the message box
    next_button = page.locator("#da-question-next")
    assert next_button.is_disabled()  # A3: nothing is picked
    page.get_by_text("Pick an answer").wait_for(timeout=WAIT_MS)
    page.get_by_text("Existing upload screen").first.wait_for(timeout=WAIT_MS)

    page.get_by_role("radio", name="Existing upload screen").check()
    page.wait_for_function("!document.getElementById('da-question-next').disabled")
    next_button.click()
    page.get_by_text("Question 2 of 2").wait_for(timeout=WAIT_MS)
    assert page.locator("#da-question-next").is_disabled()  # the next question starts unpicked

    page.get_by_role("radio", name="All sheets").check()
    page.wait_for_function("!document.getElementById('da-question-next').disabled")
    page.get_by_role("button", name="Finish").click()

    page.get_by_text("Your answers:").first.wait_for(timeout=WAIT_MS)
    assert page.locator("#da-question-modal").count() == 0 or not page.locator(
        "#da-question-modal"
    ).is_visible()
