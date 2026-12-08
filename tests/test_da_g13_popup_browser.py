"""G13-10: the popup opens with the recommended answer selected; Finish without a click sends it,
in a real browser. Skipped, not failed, when Playwright or its browser is missing (the plan's
evidence line must show the run was not skipped)."""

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


def test_g13_10_finish_without_a_click_sends_the_recommended_answer(
    make_live_page, settings, serve, monkeypatch  # noqa: F811
):
    monkeypatch.setattr(rule_agent, "get_understand_client", lambda *args, **kwargs: GapClient())
    view = da_play.to_checkpoint(settings)
    request_id = view.request.request_id
    page = make_live_page(f"{serve()}/?request={request_id}")

    page.get_by_role("button", name=flow.PROCEED_OPTION, exact=True).click(timeout=WAIT_MS)
    page.get_by_text("Question 1 of 1").wait_for(timeout=WAIT_MS)
    recommended = page.get_by_role("radio", name="Add the suggested criterion (Recommended)")
    assert recommended.is_checked()  # already selected: nothing to click
    page.get_by_role("button", name="Finish", exact=True).click()

    page.get_by_text("Your answers:").first.wait_for(timeout=WAIT_MS)
    record = flow.get_understand_view(settings, request_id).record
    assert any("NO INPUT PROVIDED" in c.then for c in record.acceptance_criteria)
