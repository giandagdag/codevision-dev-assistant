"""G16 C3: Answer later folds the card away, Reopen brings it back, both in the browser only, so
Finish afterwards passes the revision check (G16-3). Skipped, not failed, when Playwright or its
browser is missing."""

import pytest

from agents import da_rule_check_agent as rule_agent
from agents import da_understand_flow as flow
from layouts import da_question_popup_layout as popup
from pydantic_classes.da_request_record_models import QuestionAnswer
from tests import da_play
from tests.test_da_g9_inbox_browser import (  # noqa: F401  (fixtures and the fake gap client)
    WAIT_MS,
    GapClient,
    serve,
    settings,
)
from tests.test_da_question_popup_layout import _find, _questions

pytestmark = pytest.mark.usefixtures("published_rulebook")


def test_the_card_has_answer_later_on_the_left_and_back_next_on_the_right():
    card = popup.question_modal(_questions(), 1, {})

    later = _find(card, popup.QUESTION_LATER_ID)
    assert later.children == "Answer later" and later.variant == "subtle"
    row = next(  # the button row: Answer later first, then the Back/Next group
        c for c in _all_groups(card) if later in c.children
    )
    assert row.children[0] is later and row.justify == "space-between"
    assert _find(row.children[1], popup.QUESTION_BACK_ID) is not None


def _all_groups(node):
    if isinstance(node, list):
        for part in node:
            yield from _all_groups(part)
    elif node is not None and not isinstance(node, str):
        if type(node).__name__ == "Group":
            yield node
        yield from _all_groups(getattr(node, "children", None))


def test_answer_later_then_reopen_then_finish_has_no_revision_error(
    make_live_page, settings, serve, monkeypatch  # noqa: F811
):
    monkeypatch.setattr(rule_agent, "get_understand_client", lambda *args, **kwargs: GapClient())
    request_id = da_play.to_checkpoint(settings).request.request_id
    page = make_live_page(f"{serve()}/?request={request_id}")
    page.get_by_role("button", name=flow.PROCEED_OPTION, exact=True).click(timeout=WAIT_MS)
    page.get_by_text("Question 1 of 1").wait_for(timeout=WAIT_MS)

    page.get_by_role("button", name="Answer later", exact=True).click()
    page.get_by_text("Question 1 of 1").wait_for(state="hidden", timeout=WAIT_MS)
    reopen = page.get_by_role("button", name="Answer the open questions (1)", exact=True)
    reopen.wait_for(timeout=WAIT_MS)
    assert page.locator("#da-send").is_disabled()

    reopen.click()
    page.get_by_text("Question 1 of 1").wait_for(timeout=WAIT_MS)
    page.get_by_role("button", name="Finish", exact=True).click()

    page.get_by_text("Your answers:").first.wait_for(timeout=WAIT_MS)
    assert "changed elsewhere" not in page.content()
    assert flow.get_understand_view(settings, request_id).open_questions == 0


# --- #144 option B: the chat composer's step buttons are off while questions are open ---

DISABLED_CHOICES_JS = """() => [...document.querySelectorAll('button')].filter(
    b => b.disabled && b.closest('.da-off-hint') && b.id !== 'da-send')
    .map(b => b.textContent.trim())"""  # Send is off too, with its own reason


def _off_with_tip(page, name):
    button = page.get_by_role("button", name=name, exact=True)
    assert button.is_disabled()
    page.keyboard.press("Shift")  # keyboard focus, like the G7 tooltip test
    button.locator("xpath=..").focus()  # a disabled button takes no focus: its span does
    page.get_by_text("Answer the open questions first").first.wait_for(timeout=WAIT_MS)


def _state(config, request_id, approach=False):
    """What a pressed step button would change: status and revisions (and the Approach step)."""
    view = flow.get_understand_view(config, request_id)
    state = (view.request.status, view.revision)
    if approach:
        from agents import da_approach_flow

        state += (da_approach_flow.get_approach_view(config, request_id).revision,)
    return state


def test_understand_confirm_is_off_after_answer_later_and_back_after_finish(
    make_live_page, settings, serve, monkeypatch  # noqa: F811
):
    monkeypatch.setattr(rule_agent, "get_understand_client", lambda *args, **kwargs: GapClient())
    request_id = da_play.to_checkpoint(settings).request.request_id
    page = make_live_page(f"{serve()}/?request={request_id}")
    page.get_by_role("button", name=flow.PROCEED_OPTION, exact=True).click(timeout=WAIT_MS)
    page.get_by_text("Question 1 of 1").wait_for(timeout=WAIT_MS)
    page.get_by_role("button", name="Answer later", exact=True).click()
    page.get_by_text("Question 1 of 1").wait_for(state="hidden", timeout=WAIT_MS)

    # On this screen the Confirm bar is not drawn at all while questions are open (the unit test
    # below pins that Confirm is off with the reason if it is drawn): no step button is usable
    before = _state(settings, request_id)
    confirm = page.get_by_role("button", name=flow.PROCEED_OPTION, exact=True)
    assert confirm.count() == 0 or confirm.is_disabled()
    page.wait_for_timeout(1500)
    assert _state(settings, request_id) == before

    page.get_by_role("button", name="Answer the open questions (1)", exact=True).click()
    page.get_by_role("button", name="Finish", exact=True).click()
    page.get_by_text("Your answers:").first.wait_for(timeout=WAIT_MS)
    assert page.evaluate(DISABLED_CHOICES_JS) == []


def test_approach_choices_are_off_after_answer_later_and_back_after_finish(
    make_live_page, settings, serve, monkeypatch  # noqa: F811
):
    from datetime import UTC, datetime

    from agents.da_package_question import ask_about_package

    request_id = da_play.to_checkpoint(settings).request.request_id
    page = make_live_page(f"{serve()}/?request={request_id}")
    page.get_by_role("button", name=flow.PROCEED_OPTION, exact=True).click(timeout=WAIT_MS)
    page.get_by_role("button").filter(has_text="Findings look right").click(timeout=WAIT_MS)
    page.get_by_text("Choose an option", exact=False).first.wait_for(timeout=WAIT_MS)
    assert ask_about_package(settings, request_id, "yaml2", datetime(2026, 12, 9, tzinfo=UTC))
    page.goto(f"{serve()}/?request={request_id}")
    page.get_by_role("button", name="Answer later", exact=True).click(timeout=WAIT_MS)

    steps = page.evaluate(DISABLED_CHOICES_JS)
    assert steps
    name = steps[0]
    _off_with_tip(page, name)
    before = _state(settings, request_id, approach=True)
    page.get_by_role("button", name=name, exact=True).click(force=True, timeout=2000)
    page.wait_for_timeout(1500)
    assert _state(settings, request_id, approach=True) == before

    page.get_by_role("button", name="Answer the open questions (1)", exact=True).click()
    page.get_by_text("Ask to install yaml2 on the server").click()  # no answer is preselected
    page.locator("#da-question-text").fill("Needed to read the upload settings file")
    page.get_by_role("button", name="Finish", exact=True).click()
    # the package answer is not a chat message: wait for the save, then draw the page again
    for _ in range(30):
        if flow.get_understand_view(settings, request_id).open_questions == 0:
            break
        page.wait_for_timeout(500)
    assert flow.get_understand_view(settings, request_id).open_questions == 0
    page.goto(f"{serve()}/?request={request_id}")
    # G17 A1 (edited on purpose): the design question is now asked in its own card, and the old
    # choice buttons stay blocked under it, so "back on after Finish" is the card showing again
    page.get_by_text("Question 1 of 1").wait_for(timeout=WAIT_MS)
    assert page.get_by_role("radio", name=name).is_enabled()
    assert page.locator("#da-text").is_hidden()


def test_the_answer_of_question_one_is_kept_in_the_card_drawn_again():
    answers = {"gap:0": QuestionAnswer(key="gap:0", option="Not needed", text="A reason here")}
    card = popup.question_modal(_questions(), 0, answers)

    assert _find(card, popup.QUESTION_OPTIONS_ID).value == "Not needed"
