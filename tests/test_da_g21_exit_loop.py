"""Fix G21 A3 (G21-3) end to end: the fake build writes code that calls sys.exit in every round."""

import pytest

from agents import da_build_agent as agent
from agents import da_build_flow as flow
from agents import da_build_loop as loop
from tests.da_build_play import chat, ready_with_workspace, request_status, rounds_of

pytestmark = pytest.mark.usefixtures("published_rulebook")


def test_round_3_never_runs_when_the_code_exits_the_same_way_twice(make_settings, monkeypatch):
    settings = make_settings()
    request_id = ready_with_workspace(settings)[0]
    # always_fail: the fix round writes the same text, so the exit stays on the same line
    monkeypatch.setattr(agent, "FAKE_SWITCHES", frozenset({"exit_code", "always_fail"}))
    flow.start_build(settings, request_id, flow.get_revision(settings, request_id))

    assert loop.run_build(settings, request_id) == "done"

    records = rounds_of(settings, request_id)
    assert len(records) == 2  # the third round would only repeat the second
    assert any(p.code == "A10" for p in records[-1].layer_a.problems)
    said = chat(settings, request_id, "assistant")[-1]
    assert "the same way in 2 rounds" in said and "Code stopped the program" in said
    assert request_status(settings, request_id) == "NOT_PASSING"
