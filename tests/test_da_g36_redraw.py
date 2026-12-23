"""Fix G36 in a real browser: the full-list card when the page is drawn again, and its pictures.
Skipped, not failed, when Playwright or its browser is missing."""

import os

import pytest

from tests.test_da_g9_inbox_browser import WAIT_MS, serve, settings  # noqa: F401  (fixtures)
from tests.test_da_g36_browser import (  # noqa: F401  (open_card is a fixture)
    BOX,
    NEXT,
    OVERLAP_JS,
    PICK,
    MergeAI,
    _choose,
    _joined,
    _pick,
    _wait_box,
    open_card,
)

pytestmark = pytest.mark.usefixtures("published_rulebook")
# what he must read is inside the visible part of the card, above the sticky Back and Next
IN_VIEW_JS = """(ids) => {
    const card = document.getElementById('da-question-modal').getBoundingClientRect();
    const footer = document.getElementById('da-question-next').getBoundingClientRect();
    return ids.filter(id => {
        const r = document.getElementById(id).getBoundingClientRect();
        return r.height === 0 || r.top < card.top || r.bottom > footer.top;
    });
}"""
REDRAW_JS = "window.dash_clientside.set_props('da-refresh', {data: 99})"


def test_an_edited_merge_survives_a_redraw_and_is_not_asked_again(open_card):  # noqa: F811
    ai = MergeAI()
    page, _ = open_card(ai)
    _choose(page, "Merge with a criterion")
    _wait_box(page, _joined(3))
    edited = _joined(3) + " today"
    page.locator(BOX).fill(edited)
    page.wait_for_timeout(300)

    page.evaluate(REDRAW_JS)
    page.wait_for_timeout(2000)

    assert page.locator(BOX).input_value() == edited
    assert page.locator(PICK).input_value().startswith("AC-3: ")
    assert ai.asked == ["best"]


def test_a_redraw_while_the_ai_works_asks_again_and_the_card_is_filled(open_card):  # noqa: F811
    ai = MergeAI(hold=["best"])
    page, _ = open_card(ai)
    _choose(page, "Merge with a criterion")
    page.get_by_text("Merging...").wait_for(timeout=WAIT_MS)

    page.evaluate(REDRAW_JS)
    page.wait_for_timeout(2000)
    assert page.locator(NEXT).is_disabled()
    ai.gates["best"].set()

    _wait_box(page, _joined(3))
    page.wait_for_function("!document.getElementById('da-question-next').disabled")
    assert ai.asked == ["best", "best"]


def test_t12_the_open_dropdown_shows_the_criteria_and_nothing_overlaps(open_card):  # noqa: F811
    page, _ = open_card(MergeAI())
    _choose(page, "Replace a criterion")
    page.locator(PICK).click()
    page.get_by_role("option", name="AC-1: ").wait_for(timeout=WAIT_MS)
    assert page.get_by_role("option").count() == 20
    page.keyboard.press("Escape")

    _pick(page, "AC-20")  # the last one is reached by scrolling the list

    assert page.locator(PICK).input_value().startswith("AC-20: ")
    page.wait_for_timeout(300)
    assert page.evaluate(OVERLAP_JS) == {"bad": [], "out": 0}
    chat_right = page.locator("#da-question-modal").bounding_box()
    assert chat_right["x"] + chat_right["width"] <= 1366


def test_t12_he_sees_the_merge_without_scrolling(open_card):  # noqa: F811
    ai = MergeAI(hold=["best"])
    page, _ = open_card(ai)
    _choose(page, "Merge with a criterion")
    page.get_by_text("Merging...").wait_for(timeout=WAIT_MS)
    page.wait_for_timeout(400)
    assert page.evaluate(IN_VIEW_JS, ["da-question-merge"]) == []

    ai.gates["best"].set()
    _wait_box(page, _joined(3))
    page.wait_for_timeout(400)

    ids = ["da-question-pick", "da-question-old", "da-question-criterion"]
    assert page.evaluate(IN_VIEW_JS, ids) == []

    page.locator(BOX).fill("not a criterion")
    page.locator(NEXT).click()
    page.get_by_text("Please write it as").wait_for(timeout=WAIT_MS)
    page.wait_for_timeout(400)
    assert page.evaluate(IN_VIEW_JS, ["da-question-error"]) == []


@pytest.mark.skipif(
    not os.path.exists("logs/da_shots.flag"), reason="create logs/da_shots.flag to refresh images"
)
def test_g36_screenshots_for_the_docs(open_card):  # noqa: F811
    page, _ = open_card(MergeAI())
    page.screenshot(path="docs/g36-full-list-1366.png")
    _choose(page, "Merge with a criterion")
    _wait_box(page, _joined(3))
    page.wait_for_timeout(400)
    page.screenshot(path="docs/g36-merge-1366.png")
