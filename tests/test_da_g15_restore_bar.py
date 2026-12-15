"""G15 P1 and P2: the bar after a passing check run that still has a Must fix."""

import pytest

from agents import da_refine_actions as actions
from agents import da_refine_flow as rflow
from agents import da_refine_lanes as lanes
from tests.da_old_shapes import passing_check_with_a_must_fix

pytestmark = pytest.mark.usefixtures("published_rulebook")


def _bar(make_settings, monkeypatch):
    settings = make_settings()
    request_id, _ = passing_check_with_a_must_fix(settings, monkeypatch)
    return settings, request_id


def test_p2_the_bar_leads_with_the_must_fix_and_has_at_most_5_buttons(make_settings, monkeypatch):
    settings, request_id = _bar(make_settings, monkeypatch)

    box = actions.get_refine_bar(settings, request_id)

    # G17 C-S1b: one merged line, and "My edit is right" stays (5 buttons with Re-scan and Help).
    assert box.note.startswith("Your edits pass all tests. Handoff unlocks when ")
    assert "is fixed." in box.note and box.note.endswith("See the Tests tab.")
    assert len(box.buttons) <= 4  # the page adds Get help: 5 in all
    assert "edit_right" in [key for key, _ in box.buttons]
    assert [label for _, label in box.buttons][0] == "Fix my edit"
    assert "Restore an earlier version" in [label for _, label in box.buttons]


def test_p2_the_restore_list_stands_alone_once_opened(make_settings, monkeypatch):
    settings, request_id = _bar(make_settings, monkeypatch)
    actions.perform_refine(
        settings, rflow.RESTORE_KEY, request_id, lanes.get_refine_revision(settings, request_id)
    )

    keys = [key for key, _ in actions.get_refine_bar(settings, request_id).buttons]

    assert "restore_cancel" in keys
    assert all(k.startswith("restore_") for k in keys)  # no Fix my edit, no Check my edits


def test_p1_restoring_a_build_that_did_not_pass_asks_first(make_settings, monkeypatch):
    settings, request_id = _bar(make_settings, monkeypatch)
    actions.perform_refine(
        settings, rflow.RESTORE_KEY, request_id, lanes.get_refine_revision(settings, request_id)
    )
    box = actions.get_refine_bar(settings, request_id)
    pick = next(key for key, _ in box.buttons if key.startswith("restore_pick:"))
    actions.perform_refine(
        settings, pick, request_id, lanes.get_refine_revision(settings, request_id)
    )

    box = actions.get_refine_bar(settings, request_id)

    assert "did not pass. Your edits passed all" in box.note and "1 Must fix" in box.note
    assert box.buttons == [("restore_cancel", "Keep my edits")]
    assert ("restore_go", f"Restore build {box.restore_build}") in box.browser_buttons
