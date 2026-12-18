"""Fix G17 Z2: today's behaviour pinned BEFORE any G17 code. These pass on the untouched source.

Most rows are already covered by older tests (named in each docstring); this file holds the
pure-rule pins in one place so a G17 step that changes one on purpose edits it by name.
"""

import pytest

from agents import da_approach_flow as flow
from agents.da_approach_agent import ScriptedApproachClient
from agents.da_handoff_screen import make_handoff_box
from agents.da_refine_screen import make_refine_box
from pydantic_classes.da_handoff_models import HandoffState, HandoffView
from tests.da_approach_play import discovery_confirmed_id, proposed, texts

pytestmark = pytest.mark.usefixtures("published_rulebook")

SECOND = {
    "question": "Which sheets are read?",
    "impact": "Decides whether hidden sheets are read.",
    "options": ["Visible sheets only", "All sheets"],
}


def two_choices(data):
    data["design_choices"].append(SECOND)


@pytest.fixture
def settings(make_settings):
    return make_settings()


@pytest.fixture
def request_id(settings):
    return discovery_confirmed_id(settings)


# --- the Approach `choices` step as it is today (changes in G17 step 5, spec A1/A6) ---


def test_choices_step_has_one_button_per_option_then_help_and_a_typing_prompt(settings, request_id):
    view = proposed(settings, request_id, two_choices)

    assert view.step == "choices"
    assert [label for _, label in view.buttons] == [
        "Existing upload screen", "New upload screen", "I need help deciding"
    ]
    assert view.text_prompt == "Other, type here"


def test_the_last_answer_makes_exactly_one_settle_call(settings, request_id):
    """4-12 (test_da_approach_flow_choices): the Phase 4 rule G17 keeps."""
    from tests.da_approach_play import Tweaked

    view = proposed(settings, request_id, two_choices)
    settle = Tweaked("settle")

    view = flow.choose_design_option(
        settings, request_id, "Existing upload screen", view.revision, generator=settle
    )
    assert settle.prompts == []
    view = flow.choose_design_option(
        settings, request_id, "All sheets", view.revision, generator=settle
    )

    assert len(settle.prompts) == 1 and view.step == "review"


def test_help_waits_with_an_open_item_and_makes_no_settle_call(settings, request_id):
    """4-15: 'I need help deciding' waits (rule G5)."""
    view = proposed(settings, request_id, two_choices)

    view = flow.choose_design_option(
        settings, request_id, "I need help deciding", view.revision,
        generator=ScriptedApproachClient("settle"),
    )  # fmt: skip

    assert view.step == "choices" and view.open_item


def test_the_choice_and_its_answer_are_chat_lines(settings, request_id):
    view = proposed(settings, request_id, two_choices)

    view = flow.choose_design_option(
        settings, request_id, "Existing upload screen", view.revision,
        generator=ScriptedApproachClient("settle"),
    )  # fmt: skip

    assert "Existing upload screen" in texts(view, "developer")


# --- the Refine box (8-1, 8-2, 8-12) ---


def test_8_1_a_written_request_offers_refine_rescan_restore():
    box = make_refine_box("READY_FOR_REVIEW", "b_written", 0, 5)

    assert box.offered and box.text_open
    assert [key for key, _ in box.browser_buttons] == ["rescan"]
    assert [key for key, _ in box.buttons] == ["restore"]


def test_8_1_check_my_edits_shows_only_when_edits_wait():
    box = make_refine_box("READY_FOR_REVIEW", "b_written", 0, 5, has_edits=True)

    # G17 C2: the label is now "Run tests on my changes" (the older full set, no screen given).
    assert [label for _, label in box.buttons] == [
        "Run tests on my changes",
        "Restore an earlier version",
    ]


def test_8_2_no_refine_box_off_b_written_or_off_status():
    assert not make_refine_box("READY_FOR_REVIEW", "b_start", 0, 5).offered
    assert not make_refine_box("HANDED_OFF", "b_written", 0, 5).offered
    assert not make_refine_box("BUILDING", "b_written", 0, 5).offered


def test_8_12_the_cap_closes_the_text_box_but_rescan_and_restore_stay():
    box = make_refine_box("NOT_PASSING", "b_written", 5, 5)

    assert box.offered and not box.text_open
    assert box.browser_buttons and box.buttons


# --- the Handoff box (10-1 to 10-10) ---


def view_at(step: str) -> HandoffView:
    return HandoffView(state=HandoffState(request_id="CVDA-2026-0001", step=step, revision=3))


def test_10_start_offers_only_ready():
    # G17 C6: Ready for handoff is now one browser button (it was a server button, then a check).
    box = make_handoff_box("READY_FOR_REVIEW", view_at("h_start"))

    assert box.browser_buttons == [("handoff_ready", "Ready for handoff")] and not box.buttons


def test_10_blocked_findings_hides_ready_and_opens_the_tests_tab():
    # G17 C-S1: Ready is hidden while a fix is open; the Tests tab still opens.
    box = make_handoff_box("READY_FOR_REVIEW", view_at("h_blocked_findings"), screen="C-S1")

    assert not box.buttons and not box.browser_buttons and box.open_tab == "tests"


def test_10_old_checking_steps_open_like_start_and_download_asks_for_an_upload():
    # G17 C6, C8: no "Check my folder" step any more; older rows at h_checking open like h_start.
    for step in ("h_checking", "h_blocked_folder"):
        picker = make_handoff_box("READY_FOR_REVIEW", view_at(step))
        download = make_handoff_box("READY_FOR_REVIEW", view_at(step), "download")

        assert [label for _, label in picker.browser_buttons] == ["Ready for handoff"]
        assert [label for _, label in download.browser_buttons] == ["Ready for handoff"]
        assert download.hint == "Asks you to upload your folder."


def test_10_not_passing_has_no_button_and_handed_off_is_locked():
    not_passing = make_handoff_box("NOT_PASSING", view_at("h_start"))
    assert not not_passing.offered and not_passing.note

    done = make_handoff_box("HANDED_OFF", view_at("h_done"))
    assert done.locked and done.open_tab == "audit"
