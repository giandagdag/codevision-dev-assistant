"""G17 step 9 (C7, C10): Accept on the last open finding clears the screen to C-S2, guards kept."""

import pytest

from agents import da_build_flow as flow
from agents import da_tester_flow as tester_flow
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from tests.da_build_play import request_status
from tests.da_refine_play import written_request
from tests.da_tree import all_text, components

pytestmark = pytest.mark.usefixtures("published_rulebook")

REASON = "Made-up reason: the team agreed to leave this as it is."


@pytest.fixture
def settings(make_settings, monkeypatch):
    settings = make_settings()
    monkeypatch.setattr(cb, "get_settings", lambda: settings)
    return settings


def button_labels(request_id) -> list[str]:
    tree = cb.show_page(f"?request={request_id}", 0)
    return [all_text(b) for b in components(tree, "Button")]


def open_should_fixes(settings, request_id):
    return [
        row.finding.finding_id
        for row in tester_flow.get_tester_view(settings, request_id).rows
        if row.state == "open" and row.finding.severity == "should_fix"
    ]


def click_accept(settings, request_id, finding_id):
    """The Accept button press, through the page callback the browser calls."""
    state = {
        "request_id": request_id,
        "revision": flow.get_revision(settings, request_id),
        "build": True,
    }
    index = f"accept:{finding_id}"
    return cb.perform_finding_action(settings, index, {finding_id: REASON}, state, 0)


def test_g17_13_accepting_the_last_open_fix_gives_ready_for_handoff_without_a_reload(settings):
    request_id, _ = written_request(settings)
    ids = open_should_fixes(settings, request_id)
    assert ids, "the fixture should leave at least one Should fix open"
    assert "Ready for handoff" not in button_labels(request_id)

    for finding_id in ids:
        refresh, message = click_accept(settings, request_id, finding_id)
        assert message == ""

    assert refresh >= 1  # the counter moves, so the page redraws itself
    labels = button_labels(request_id)
    assert "Ready for handoff" in labels
    assert "Handoff unlocks when" not in all_text(cb.show_page(f"?request={request_id}", 0))
    assert request_status(settings, request_id) != "HANDED_OFF"  # accept alone never hands off


def test_g17_17_a_second_accept_is_refused_by_the_flow_guard(settings):
    request_id, _ = written_request(settings)
    finding_id = open_should_fixes(settings, request_id)[0]
    click_accept(settings, request_id, finding_id)

    _, message = click_accept(settings, request_id, finding_id)

    assert "already" in message  # the flow guard still speaks, nothing changed
