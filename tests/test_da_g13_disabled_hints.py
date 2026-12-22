"""G13 step 14 (U1): a disabled button says why, from constants; an unknown cause is logged."""

import logging

import dash_mantine_components as dmc

from agents import da_disabled_reasons as reasons
from callbacks.screen_callbacks.da_developer_assistant_page_callbacks import busy_reason
from layouts.da_developer_assistant_page import SEND_ID, _composer
from layouts.da_lock_buttons import explain_disabled, off_hint


def _tooltips(node) -> list:
    found = []
    if isinstance(node, list | tuple):
        for part in node:
            found += _tooltips(part)
    elif hasattr(node, "children"):
        found += [node] if isinstance(node, dmc.Tooltip) else []
        found += _tooltips(node.children)
    return found


def test_a_disabled_button_gets_a_hover_and_focus_hint():  # G13-22
    wrapped = off_hint(dmc.Button("Dispute", disabled=True), "Dispute is off while waiting.")
    assert isinstance(wrapped, dmc.Tooltip) and wrapped.label == "Dispute is off while waiting."
    assert wrapped.events == {"hover": True, "focus": True, "touch": True}
    assert wrapped.children.tabIndex == 0  # the span takes the Tab key; a disabled button cannot


def test_a_button_that_is_on_or_a_blank_reason_is_left_alone():
    on = dmc.Button("Dispute")
    assert off_hint(on, "x") is on
    off = dmc.Button("Dispute", disabled=True)
    assert off_hint(off, "") is off


def test_the_walk_wraps_listed_buttons_once():
    page = [dmc.Group([dmc.Button("Build", disabled=True), dmc.Button("Other", disabled=True)])]

    def reason_for(button):
        return "Build is off." if button.children == "Build" else ""

    explain_disabled(page, reason_for)
    explain_disabled(page, reason_for)  # a second walk must not wrap it again

    assert len(_tooltips(page)) == 1
    assert isinstance(page[0].children[1], dmc.Button)


def test_the_reason_follows_the_three_conditions():
    assert reasons.tests_reason(True, "ESCALATION_REQUIRED", False, True) == (
        reasons.WAITING_FOR_SENIOR
    )
    assert reasons.tests_reason(False, "NOT_PASSING", True, True) == reasons.BUILD_RUNNING
    assert reasons.tests_reason(True, "HANDED_OFF", False, True) == reasons.WRONG_STAGE
    assert reasons.tests_reason(True, "NOT_PASSING", True, False) == reasons.NOT_REVIEWED
    assert reasons.tests_reason(True, "NOT_PASSING", True, True) == ""


def test_an_unknown_cause_logs_ids_only_and_shows_a_code(caplog):
    with caplog.at_level(logging.WARNING):
        text = reasons.unknown_reason("CVDA-2026-0007", "Dispute")
    assert text.startswith("Off for an unknown reason (DA-E-") and text.endswith(")")
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert "CVDA-2026-0007" in logged and "Dispute" in logged and text[-8:-1] in logged


def test_busy_reason_names_the_five_buttons_only():
    def named(label, **kw):
        return busy_reason(dmc.Button(label, **kw))

    assert named("Dispute") == "Dispute is off while the AI is working on this request."
    assert named("Send 2 disputes to my senior").startswith("Send disputes is off")
    assert named("Build").startswith("Build is off")
    assert named("Proceed with this understanding").startswith("Confirm is off")
    assert named("Send", id=SEND_ID).startswith("Send is off")
    assert named("Withdraw") == ""


def test_the_composer_send_says_why_it_is_closed():  # G13-22
    box = _composer("choices", ["Option A"], False, "")
    labels = [t.label for t in _tooltips(box)]
    assert any(label.startswith("Send is off") for label in labels)
