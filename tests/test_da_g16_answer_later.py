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


def test_the_answer_of_question_one_is_kept_in_the_card_drawn_again():
    answers = {"gap:0": QuestionAnswer(key="gap:0", option="Not needed", text="A reason here")}
    card = popup.question_modal(_questions(), 0, answers)

    assert _find(card, popup.QUESTION_OPTIONS_ID).value == "Not needed"
