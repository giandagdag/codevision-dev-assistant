"""G13 step 9h (P7-5): the popup matrix in a real browser, on a gap question: every option is drawn,
the text boxes show for the options that need them, Back is off on question 1, and the answer
survives a reload (F5). Skipped, not failed, when Playwright or its browser is missing."""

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

REASON = "The legacy screen needs this exact wording"


def _open_popup(make_live_page, settings, serve, monkeypatch):  # noqa: F811
    monkeypatch.setattr(rule_agent, "get_understand_client", lambda *args, **kwargs: GapClient())
    request_id = da_play.to_checkpoint(settings).request.request_id
    page = make_live_page(f"{serve()}/?request={request_id}")
    page.get_by_role("button", name=flow.PROCEED_OPTION, exact=True).click(timeout=WAIT_MS)
    page.get_by_text("Question 1 of 1").wait_for(timeout=WAIT_MS)
    return page, request_id


def test_every_option_and_button_is_drawn_and_boxes_follow_the_option(
    make_live_page, settings, serve, monkeypatch  # noqa: F811
):
    page, _ = _open_popup(make_live_page, settings, serve, monkeypatch)
    for name in (
        "Add the suggested criterion (Recommended)", "Not needed", "My own answer", "I need help"
    ):
        assert page.get_by_role("radio", name=name).count() == 1
    assert page.get_by_role("button", name="Back", exact=True).is_disabled()
    assert page.get_by_role("button", name="Finish", exact=True).is_enabled()

    box = page.get_by_label("Your reason (at least 10 characters)")
    assert not box.is_visible()  # hidden for the recommended option
    page.get_by_role("radio", name="Not needed").check()
    box.wait_for(timeout=WAIT_MS)
    page.get_by_role("radio", name="My own answer").check()
    page.get_by_label("Your own answer").wait_for(timeout=WAIT_MS)
    page.get_by_role("radio", name="I need help").check()
    page.get_by_label("Note for the senior (optional)").wait_for(timeout=WAIT_MS)


def test_a_short_reason_is_refused_in_the_popup_and_finish_then_works(
    make_live_page, settings, serve, monkeypatch  # noqa: F811
):
    page, request_id = _open_popup(make_live_page, settings, serve, monkeypatch)
    page.get_by_role("radio", name="Not needed").check()
    page.get_by_label("Your reason (at least 10 characters)").fill("short")
    page.get_by_role("button", name="Finish", exact=True).click()
    page.get_by_text("Please type a reason of at least").wait_for(timeout=WAIT_MS)

    page.get_by_label("Your reason (at least 10 characters)").fill(REASON)
    page.get_by_role("button", name="Finish", exact=True).click()
    page.get_by_text("Your answers:").first.wait_for(timeout=WAIT_MS)
    page.reload()  # F5: still one "Your answers", no popup again
    page.get_by_text("Your answers:").first.wait_for(timeout=WAIT_MS)
    assert page.get_by_text("Your answers:").count() == 1
    assert flow.get_understand_view(settings, request_id).open_questions == 0
