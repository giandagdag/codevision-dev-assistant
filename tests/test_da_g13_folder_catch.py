"""G13 step 15 (U3): the folder-pick hops never end in a blank screen: a code and a log line."""

import logging

import pytest

from agents import da_workspace_flow as flow
from callbacks.screen_callbacks import da_workspace_callbacks as wcb
from layouts import da_workspace_panel as panel
from tests.da_build_play import ready_with_workspace
from tests.da_workspace_play import facts_of

pytestmark = pytest.mark.usefixtures("published_rulebook")


@pytest.fixture
def settings(make_settings):
    return make_settings()


def _ctx(settings, request_id):
    from agents import da_build_flow as build

    return panel.workspace_context(
        flow.get_workspace_view(settings, request_id), build.get_build_view(settings, request_id)
    )


def _facts_event(settings, request_id, folder, kind="facts"):
    facts = facts_of(settings, request_id, folder).model_dump(mode="json")
    return {"kind": kind, "nonce": 1, "facts": facts}


def test_the_same_stored_folder_picked_again_is_handled(settings):  # G13-23
    request_id, folder = ready_with_workspace(settings)
    ctx = _ctx(settings, request_id)
    for _ in range(2):  # the second pick has the same value as the one stored
        out = wcb.handle_workspace_event(
            settings, _facts_event(settings, request_id, folder), ctx, 0
        )
        assert "DA-E-" not in str(out[3])
        ctx = _ctx(settings, request_id)


def test_a_folder_that_lost_its_files_gets_a_message_not_a_crash(settings):  # G13-23
    request_id, folder = ready_with_workspace(settings)
    event = _facts_event(settings, request_id, folder, "scan_facts")
    event["facts"]["files"] = []  # the saved folder no longer holds anything
    out = wcb.handle_workspace_event(settings, event, _ctx(settings, request_id), 0)
    assert len(out) == 4  # an answer came back; nothing raised


def test_an_unexpected_error_in_hop_two_shows_a_code_and_logs_the_cause(
    settings, monkeypatch, caplog
):
    request_id, folder = ready_with_workspace(settings)

    def boom(*args, **kwargs):
        raise RuntimeError("disk exploded")

    monkeypatch.setattr(flow, "rescan", boom)
    event = _facts_event(settings, request_id, folder, "scan_facts")
    with caplog.at_level(logging.ERROR):
        *_, message = wcb.handle_workspace_event(settings, event, _ctx(settings, request_id), 0)
    assert message.startswith("Something went wrong with your folder (DA-E-")
    code = message.split("(")[1].split(")")[0]
    assert code in " ".join(r.getMessage() for r in caplog.records)


def test_an_unexpected_error_in_hop_four_shows_a_code(settings, monkeypatch):
    request_id, folder = ready_with_workspace(settings)

    def boom(*args, **kwargs):
        raise RuntimeError("disk exploded")

    monkeypatch.setattr(flow, "save_check", boom)
    event = _facts_event(settings, request_id, folder)
    report = {"written": [], "nonce": 1}
    _, message = wcb.finish_workspace_write(
        settings, report, event, _ctx(settings, request_id), 0
    )
    assert "DA-E-" in message
