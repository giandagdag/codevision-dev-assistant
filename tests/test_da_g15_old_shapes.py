"""Fix G15 Z6: data saved before G15 still reads today. These pin today's readers; the new G15
reading (error type, P1/P2 bar) is tested in later steps."""

import pytest

from agents import da_refine_actions as actions
from agents import da_refine_flow as rflow
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from pydantic_classes.da_build_models import TestOutcome
from tests.da_old_shapes import (
    old_error_outcome,
    passing_check_with_a_must_fix,
    restore_picker_with_untested_edits,
)
from tests.da_tree import all_text

pytestmark = pytest.mark.usefixtures("published_rulebook")


@pytest.fixture
def settings(make_settings, monkeypatch):
    settings = make_settings()
    monkeypatch.setattr(cb, "get_settings", lambda: settings)
    return settings


def test_an_error_outcome_with_no_exception_type_still_loads():
    outcome = TestOutcome.model_validate(old_error_outcome())

    assert outcome.result == "error" and outcome.message == "INVALID INPUT"
    assert outcome.traceback_tail[-1] == "ValueError: INVALID INPUT"


def test_a_restore_picker_open_with_untested_edits_lists_undo_and_cancel(settings):
    request_id, _ = restore_picker_with_untested_edits(settings)

    bar = actions.get_refine_bar(settings, request_id)

    assert bar.note == "Pick the build to go back to."
    # today Check my edits stays in the bar beside the list (P2 of G15 changes this)
    assert [label for _, label in bar.buttons] == ["Check my edits", rflow.undo_label(1), "Cancel"]
    assert "Pick the build to go back to." in all_text(cb.show_page(f"?request={request_id}", 0))


def test_a_passing_check_run_with_one_must_fix_opens_not_passing(settings, monkeypatch):
    from tests.da_build_play import request_status

    request_id, _ = passing_check_with_a_must_fix(settings, monkeypatch)

    assert request_status(settings, request_id) == "NOT_PASSING"
    page = all_text(cb.show_page(f"?request={request_id}", 0))
    assert "Must fix" in page
