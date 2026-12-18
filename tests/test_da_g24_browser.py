"""Fix G24 in a real browser: two quick Confirm v2 clicks (G24-8) and the revision question card
after a page reload (G24-9). Skipped, not failed, with no browser."""

import json

import pytest

from agents import da_refine_lanes as lanes
from agents.da_llm_client import LLMReply
from tests.da_refine_play import rev
from tests.test_da_g9_inbox_browser import WAIT_MS, serve, settings  # noqa: F401
from tests.test_da_g17_workspace_buttons import _open
from tests.test_da_rule_check_versions import RuleClient, _at_v2_checkpoint

pytestmark = pytest.mark.usefixtures("published_rulebook")

CASES = ("empty file uploaded", "empty file with only a header", "empty file read twice")


class ManyClient(RuleClient):
    """Two must-fix conflicts on the changed criteria and three gaps that share words with them."""

    def complete(self, prompt, system=None):
        conflicts = [
            {
                "criterion": c,
                "rule": "CV-PY-003",
                "why": "Not plain",
                "fix": "Given x, when y, then z",
            }
            for c in ("AC-2", "AC-3")
        ]
        gaps = [
            {"case": case, "question": "What then?", "suggested_criterion": ""} for case in CASES
        ]
        text = json.dumps({"conflicts": conflicts, "uncovered": gaps})
        return LLMReply(text=text, provider="fake", model="fake")


def test_g24_9_the_card_after_a_reload_has_no_numbered_buttons(_chromium, settings, serve):  # noqa: F811
    request_id = _at_v2_checkpoint(settings)
    lanes.confirm_revision(settings, request_id, rev(settings, request_id), client=ManyClient())
    count = len(lanes.get_refine_state(settings, request_id).check_conflicts) + len(
        lanes.get_refine_state(settings, request_id).check_gaps
    )
    # 2 conflicts and 3 gaps come in; V3 keeps only those tied to a changed criterion (now 3)
    assert count == 3
    context, page = _open(_chromium, f"{serve()}/?request={request_id}", "")
    try:
        page.get_by_text(f"Question 1 of {count}").wait_for(timeout=WAIT_MS)
        page.reload()  # the F5 case: the card is drawn from the saved state
        page.get_by_text(f"Question 1 of {count}").wait_for(timeout=WAIT_MS)
        assert page.get_by_text("Change it myself").count() == 0
        # the composer is hidden while the card shows, so the button is in the page but off
        confirm = page.locator("button", has_text="Confirm v2")
        assert confirm.count() == 1 and confirm.is_disabled()
    finally:
        context.close()


def test_g24_8_two_quick_confirm_v2_clicks_give_one_confirm(_chromium, settings, serve):  # noqa: F811
    request_id = _at_v2_checkpoint(settings)
    context, page = _open(_chromium, f"{serve()}/?request={request_id}", "")
    try:
        button = page.get_by_role("button", name="Confirm v2", exact=True)
        button.wait_for(timeout=WAIT_MS)
        button.evaluate("b => { b.click(); b.click(); }")  # both clicks leave before any redraw
        page.wait_for_function(
            "() => !Array.from(document.querySelectorAll('button'))"
            ".some(b => b.textContent === 'Confirm v2')",
            timeout=WAIT_MS * 2,
        )
        assert page.get_by_text("Reload", exact=False).count() == 0
        assert lanes.get_refine_state(settings, request_id).step != lanes.STEP_REQ_CHECKPOINT
    finally:
        context.close()
