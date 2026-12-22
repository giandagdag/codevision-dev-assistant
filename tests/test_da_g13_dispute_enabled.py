"""G13 step 15 (U2): a Not passing build with open Must fix findings and no lock has Dispute on."""

import pytest

from agents import da_build_agent as agent
from agents import da_build_flow as flow
from agents import da_build_loop as loop
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from layouts import da_tester_panel as tp
from tests.da_build_play import ready_with_workspace
from tests.da_tree import all_text, by_id, components

pytestmark = pytest.mark.usefixtures("published_rulebook")


def _disputes(tree):
    return [
        b
        for b in components(tree, "Button")
        if isinstance(getattr(b, "id", None), dict)
        and b.id.get("type") == tp.FINDING_ACT_TYPE
        and b.id["index"].startswith("dispute:")
    ]


def test_dispute_is_on_for_every_must_fix_at_first_draw_and_after_a_reload(
    make_settings, monkeypatch
):  # G13-21
    settings = make_settings()
    monkeypatch.setattr(cb, "get_settings", lambda: settings)
    request_id = ready_with_workspace(settings)[0]
    monkeypatch.setattr(agent, "FAKE_SWITCHES", frozenset({"review_must_fix_always"}))
    flow.start_build(settings, request_id, flow.get_revision(settings, request_id))
    assert loop.run_build(settings, request_id) == "done"

    for _ in range(2):  # the second draw is what F5 does: the page is built again from the URL
        tree = cb.show_page(f"?request={request_id}", 0)
        assert "Not passing" in all_text(by_id(tree, tp.REPORT_ID))
        found = _disputes(tree)
        assert found and not any(b.disabled for b in found)
