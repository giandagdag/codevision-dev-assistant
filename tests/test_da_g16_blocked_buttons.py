"""G16 C9, G16-12: while questions are open the step buttons in the right panel are off with the
reason; reading, copying and the tabs stay on."""

from datetime import UTC, datetime

import dash_mantine_components as dmc
import pytest

from agents import da_approach_flow as approach
from agents.da_disabled_reasons import ANSWER_FIRST, STEP_BUTTON_LABELS
from agents.da_package_question import ask_about_package
from agents.da_question_popup import HELP_CHOICE
from agents.da_understand_flow import PROCEED_OPTION
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from layouts import da_developer_assistant_page as page
from layouts.da_lock_buttons import block_step_buttons, is_step_button
from tests.da_build_play import ready_with_workspace
from tests.da_tree import components

pytestmark = pytest.mark.usefixtures("published_rulebook")


def test_the_step_button_words_are_the_flow_constants():
    assert set(STEP_BUTTON_LABELS) == {
        PROCEED_OPTION,
        page.BUILD_LABEL,
        "Dispute",
        approach.ACCEPT_PLAN_OPTION,
    }


def test_only_the_step_buttons_go_off_and_each_says_why():
    panel = dmc.Box(
        [
            dmc.Button("Build"),
            dmc.Button(PROCEED_OPTION),
            dmc.Button("Dispute"),
            dmc.Button("Send 2 disputes to my senior"),
            dmc.Button(approach.ACCEPT_PLAN_OPTION),
            dmc.Button("Show details"),
            dmc.Button("Copy"),
        ]
    )

    block_step_buttons(panel, ANSWER_FIRST)

    off = [b for b in components(panel, "Button") if getattr(b, "disabled", False)]
    on = [b for b in components(panel, "Button") if not getattr(b, "disabled", False)]
    assert len(off) == 5 and {b.children for b in on} == {"Show details", "Copy"}
    tips = components(panel, "Tooltip")
    assert len(tips) == 5 and all(t.label == ANSWER_FIRST for t in tips)


def test_the_composer_choices_go_off_with_the_reason_but_help_stays_on():
    # #144 B: the Understand Confirm bar and the Approach design buttons are chat composer choices
    bar = page._choices_bar([PROCEED_OPTION, "Add detail", HELP_CHOICE, "Cancel build"])
    options = page._approach_bar([("a", "Existing upload screen"), ("b", "New screen")], "note")

    for part in (bar, options):
        block_step_buttons(part, ANSWER_FIRST)

    buttons = [*components(bar, "Button"), *components(options, "Button")]
    off = {b.children for b in buttons if getattr(b, "disabled", False)}
    assert off == {PROCEED_OPTION, "Add detail", "Existing upload screen", "New screen"}
    assert HELP_CHOICE not in off and "Cancel build" not in off  # stop buttons stay usable
    assert len(components(bar, "Tooltip")) + len(components(options, "Tooltip")) == 4


def test_a_finished_build_with_an_open_question_blocks_dispute_and_keeps_the_report_on(
    make_settings, monkeypatch
):  # G16-12 on a real drawn page: Dispute is on the Tests tab, in the right panel
    from agents import da_build_agent as agent
    from agents import da_build_flow as build_flow
    from agents import da_build_loop as loop

    settings = make_settings()
    monkeypatch.setattr(cb, "get_settings", lambda: settings)
    request_id = ready_with_workspace(settings)[0]
    monkeypatch.setattr(agent, "FAKE_SWITCHES", frozenset({"review_must_fix_always"}))
    build_flow.start_build(settings, request_id, build_flow.get_revision(settings, request_id))
    assert loop.run_build(settings, request_id) == "done"
    ask_about_package(settings, request_id, "yaml2", datetime(2026, 12, 9, tzinfo=UTC))

    side = cb.show_page(f"?request={request_id}", 0)[-1].children[1]

    disputes = [b for b in components(side, "Button") if b.children == "Dispute"]
    assert disputes and all(b.disabled for b in disputes)
    tips = [t for t in components(side, "Tooltip") if t.label == ANSWER_FIRST]
    assert len(tips) >= len(disputes)
    report = [b for b in components(side, "Button") if b.children == "Download report (PDF)"]
    assert report and not any(getattr(b, "disabled", False) for b in report)


def test_a_drawn_build_page_with_a_package_question_blocks_its_right_panel(
    make_settings, monkeypatch
):
    settings = make_settings()
    request_id = ready_with_workspace(settings)[0]
    ask_about_package(settings, request_id, "yaml2", datetime(2026, 12, 9, tzinfo=UTC))
    monkeypatch.setattr(cb, "get_settings", lambda: settings)

    tree = cb.show_page(f"?request={request_id}", 0)

    # WAITING #144: the build here has no findings, so the Tests tab holds no Dispute yet (the test
    # above draws one); Proceed, Build and Accept test plan are in the chat composer
    side = tree[-1].children[1]
    steps = [b for b in components(side, "Button") if is_step_button(b)]
    assert all(b.disabled for b in steps)
    # reading stays on: no other button is switched off by this rule
    others = [b for b in components(side, "Button") if not is_step_button(b)]
    assert all(not getattr(b, "disabled", False) for b in others)
    assert not any(t.disabled for t in components(side, "TabsTab") if t.value == "summary")
