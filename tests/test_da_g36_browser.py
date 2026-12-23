"""Fix G36 in a real browser at 1366 px: the full-list card (T3a, T3b, T12). Skipped, not failed,
when Playwright or its browser is missing."""

import json
import re
import threading

import pytest

from agents import da_merge_criteria as merge
from agents.da_llm_client import LLMReply
from tests.da_full_list import make_gap, request_with, session_of
from tests.test_da_g9_inbox_browser import WAIT_MS, serve, settings  # noqa: F401  (fixtures)

pytestmark = pytest.mark.usefixtures("published_rulebook")
PICK = "#da-question-pick"
BOX = "#da-question-criterion"
NEXT = "#da-question-next"
STATUS = "#da-question-merge"
SUGGESTED = make_gap(0).suggested_criterion

# every visible part of the card, top to bottom: no part starts above the end of the one before it
OVERLAP_JS = """() => {
    const card = document.getElementById('da-question-modal');
    const box = document.getElementById('da-question-pick-box');
    const shown = e => e.getBoundingClientRect().height > 0;
    const inner = Array.from(box.children).filter(shown);
    const outer = Array.from(card.children).filter(shown).slice(0, -1);  // not the sticky footer
    const bad = [];
    for (const parts of [inner, outer]) {
        for (let i = 1; i < parts.length; i++) {
            const above = parts[i - 1].getBoundingClientRect();
            const below = parts[i].getBoundingClientRect();
            if (below.top < above.bottom - 1) { bad.push(parts[i].id || parts[i].textContent); }
        }
    }
    const wide = card.getBoundingClientRect().right;
    const out = Array.from(card.querySelectorAll('*')).filter(
        e => e.getBoundingClientRect().right > wide + 1).length;
    return {bad: bad, out: out};
}"""


def _joined(number: int) -> str:
    return (
        f"Given a parcel of type {number} or the apple parcel, when the label is printed, "
        f"then the label shows code L{number}"
    )


class MergeAI:
    """Joins the gap with the first criterion it is offered. `hold` names criteria whose answer
    waits until the test lets it go."""

    model = "fake"

    def __init__(self, hold=()):
        self.gates = {name: threading.Event() for name in hold}
        self.asked = []

    def complete(self, prompt, system=None):
        offered = re.findall(r"^AC-(\d+): ", prompt, re.M)
        number = int(offered[0]) if len(offered) == 1 else 3
        name = f"AC-{number}" if len(offered) == 1 else "best"
        self.asked.append(name)
        if name in self.gates:
            self.gates[name].wait(20)
        reply = {"criterion": f"AC-{number}", "text": _joined(number)}
        return LLMReply(text=json.dumps(reply), provider="fake", model="fake")


@pytest.fixture
def open_card(make_live_page, settings, serve, monkeypatch):  # noqa: F811
    def start(ai, **more):
        monkeypatch.setattr(merge, "get_understand_client", lambda *args: ai)
        request_id = request_with(settings, 20, gaps=2, **more)
        page = make_live_page(f"{serve()}/?request={request_id}")
        page.set_viewport_size({"width": 1366, "height": 768})
        page.get_by_text("Question 1 of 2").wait_for(timeout=WAIT_MS)
        page.wait_for_timeout(500)
        return page, request_id

    return start


def _choose(page, label):
    page.get_by_role("radio", name=label).check()


def _pick(page, criterion_id):
    page.locator(PICK).click()
    page.get_by_role("option", name=f"{criterion_id}: ").click(timeout=WAIT_MS)


def _wait_pick(page, start):
    """The dropdown writes its text a moment after the pick (seconds on a slow machine)."""
    page.wait_for_function(
        "([id, start]) => document.querySelector(id).value.startsWith(start)", arg=[PICK, start],
        timeout=WAIT_MS,
    )  # fmt: skip


def _wait_box(page, text):
    page.wait_for_function(
        "([id, text]) => document.querySelector(id).value === text", arg=[BOX, text],
        timeout=WAIT_MS,
    )  # fmt: skip


def test_g36_7_merge_proposes_and_one_next_saves_it(open_card, settings):  # noqa: F811
    ai = MergeAI(hold=["best"])
    page, request_id = open_card(ai)
    assert page.get_by_text("The list is full (20 of 20).").is_visible()
    assert page.locator(PICK).is_hidden() and page.locator(BOX).is_hidden()

    _choose(page, "Merge with a criterion")
    page.get_by_text("Merging...").wait_for(timeout=WAIT_MS)
    assert page.locator(NEXT).is_disabled()
    ai.gates["best"].set()
    _wait_box(page, _joined(3))

    _wait_pick(page, "AC-3: Given a parcel of type 3")
    assert "Text now: Given a parcel of type 3," in page.inner_text("#da-question-old")
    assert page.inner_text(STATUS) == ""
    page.wait_for_timeout(1000)
    assert ai.asked == ["best"]  # writing the AI's own pick is not a new question
    assert session_of(settings, request_id).question_answers == []  # nothing saved before Next
    assert page.evaluate(OVERLAP_JS) == {"bad": [], "out": 0}

    page.locator(NEXT).click()
    page.get_by_text("Question 2 of 2").wait_for(timeout=WAIT_MS)
    (saved,) = session_of(settings, request_id).question_answers
    assert (saved.criterion, saved.text) == ("AC-3", _joined(3))
    page.wait_for_timeout(500)
    assert page.locator(PICK).is_hidden()  # the next question starts empty

    page.locator("#da-question-back").click()
    page.get_by_text("Question 1 of 2").wait_for(timeout=WAIT_MS)
    _wait_box(page, _joined(3))
    page.wait_for_timeout(1000)
    assert ai.asked == ["best"]  # a saved merge is shown, not asked again


def test_t3b_another_pick_asks_again_and_a_late_answer_is_ignored(open_card):
    ai = MergeAI(hold=["AC-5"])
    page, _ = open_card(ai)
    _choose(page, "Merge with a criterion")
    _wait_box(page, _joined(3))

    _pick(page, "AC-5")
    page.get_by_text("Merging...").wait_for(timeout=WAIT_MS)
    assert page.locator(BOX).input_value() == ""
    _pick(page, "AC-7")
    _wait_box(page, _joined(7))
    ai.gates["AC-5"].set()  # the older answer arrives now
    page.wait_for_timeout(1500)

    assert page.locator(BOX).input_value() == _joined(7)
    assert page.locator(PICK).input_value().startswith("AC-7: ")
    assert page.locator(NEXT).is_enabled()
    assert ai.asked == ["best", "AC-5", "AC-7"]

    _pick(page, "AC-3")  # the criterion the AI chose first is a normal pick too
    _wait_box(page, _joined(3))
    assert ai.asked[-1] == "AC-3"


def test_c3d_another_answer_turns_next_on_while_the_call_still_runs(open_card, settings):  # noqa: F811
    ai = MergeAI(hold=["best"])
    page, request_id = open_card(ai)
    _choose(page, "Merge with a criterion")
    page.get_by_text("Merging...").wait_for(timeout=WAIT_MS)

    _choose(page, "Replace a criterion")
    _wait_box(page, SUGGESTED)
    assert page.locator(NEXT).is_enabled() and page.inner_text(STATUS) == ""
    ai.gates["best"].set()
    page.wait_for_timeout(1500)
    assert page.locator(BOX).input_value() == SUGGESTED  # the merge text does not land here

    page.locator(NEXT).click()
    page.get_by_text("Please pick a criterion from the list first.").wait_for(timeout=WAIT_MS)
    _pick(page, "AC-4")
    page.wait_for_timeout(500)
    assert page.locator(BOX).input_value() == SUGGESTED
    page.locator(NEXT).click()
    page.get_by_text("Question 2 of 2").wait_for(timeout=WAIT_MS)
    (saved,) = session_of(settings, request_id).question_answers
    assert (saved.option, saved.criterion) == ("Replace a criterion", "AC-4")
    assert ai.asked == ["best"]


def test_g36_8_a_failed_merge_can_still_be_finished_by_hand(open_card):
    class Broken:
        model = "fake"

        def complete(self, prompt, system=None):
            raise RuntimeError("no answer")

    page, _ = open_card(Broken())
    _choose(page, "Merge with a criterion")
    page.get_by_text(merge.FAILED_MESSAGE).wait_for(timeout=WAIT_MS)

    _wait_pick(page, "AC-1: ")
    page.locator(BOX).fill(_joined(1))
    page.locator(NEXT).click()
    page.get_by_text("Question 2 of 2").wait_for(timeout=WAIT_MS)
