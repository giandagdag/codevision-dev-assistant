"""Fix G15 Z2: today's behaviour that a G15 part touches, pinned on the untouched code.

Where a test already exists it is named here and not copied (found in the Z2 sweep):
- G9 Part 2 T3 to T5 (referee, round counter skipping a referee row): tests/test_da_build_referee.py
- Fix NP N1 to N6 (load errors, missing library, set-up errors): tests/test_da_load_errors.py,
  tests/test_da_sandbox_load_error.py
- Phase 8 fix 1 F5, F8, F10, Undo my edits: tests/test_da_refine_restore_bar.py,
  tests/test_da_refine_restore.py, tests/test_da_refine_actions.py
- G12 P2/P3 (a draw that throws shows a DA-E code): tests/test_da_g12_old_data.py,
  tests/test_da_g12_every_page_opens.py
- G9 S5/S6 and G5 N6 ("Opening..." and the address): tests/test_da_g9_step17.py,
  tests/test_da_g12_click_paths_browser.py
This file adds what had no test: the runner's Error row, and the bar after a passing check run.
"""

import unittest

import pytest

from agents import da_refine_actions as actions
from agents import da_sandbox_runner as runner
from callbacks.screen_callbacks import da_developer_assistant_page_callbacks as cb
from tests.da_old_shapes import passing_check_with_a_must_fix

pytestmark = pytest.mark.usefixtures("published_rulebook")


class _Raises(unittest.TestCase):
    __test__ = False  # pytest must not run it: the test below runs it on purpose

    def test_t6(self):
        raise ValueError("INVALID INPUT")


def test_the_runner_row_for_an_error_has_message_and_tail(tmp_path):
    result = runner.RecordingResult(str(tmp_path))

    unittest.TestLoader().loadTestsFromTestCase(_Raises).run(result)

    row = result.outcomes[0]
    assert row["result"] == "error" and row["message"] == "INVALID INPUT"
    assert row["traceback_tail"][-1] == "ValueError: INVALID INPUT"
    # G15 R1 (spec line R1) adds exception_type and frames to this row; the keys it had stay
    assert {"name", "result", "message", "traceback_tail", "evidence"} <= set(row)


def test_the_bar_after_a_passing_check_run_with_a_must_fix_today(make_settings, monkeypatch):
    settings = make_settings()
    monkeypatch.setattr(cb, "get_settings", lambda: settings)
    request_id, _ = passing_check_with_a_must_fix(settings, monkeypatch)

    labels = [label for _, label in actions.get_refine_bar(settings, request_id).buttons]

    # P2 of G15 changes this list (at most 5 buttons, led by the Must fix line)
    assert labels[0] == "Fix my edit"
    assert "Restore an earlier version" in labels  # Get help is added by the page, not this bar
