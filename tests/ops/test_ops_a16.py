"""Phase A fix 16: the tick rewrites a `Next:` line that waits on closed questions (A16-1 to A16-5).
Fake gh, no network."""

import os

import chief_tick as c
import pytest

from tests.ops.test_ops_fix4_answers import NOW, Chief, FakeGh, tick

WAIT = "wait for Gian on #188 (x) and #187 (y)"


def make_status(tmp_path, nxt):
    f = tmp_path / "STATUS.md"
    f.write_text("# STATUS\nUsage: x\nStopped: no\n\n## Where we are\n"
                 f"- Next: {nxt}\n\n## Log\n", encoding="utf-8")
    return f


def next_and_log(f):
    text = f.read_text(encoding="utf-8")
    return [ln for ln in text.splitlines() if ln.startswith("- Next:")], \
        [ln for ln in text.splitlines() if "Next rewritten" in ln]


def test_a16_1_closed_questions_with_a_worker_running(tmp_path):
    f = make_status(tmp_path, WAIT)
    c._write_note(c.running_path(), {"agent": "builder"})
    assert c._fix_stale_next(f, FakeGh(issues=())) is True
    nxt, log = next_and_log(f)
    assert nxt == ["- Next: check the builder result (#188, #187 closed)"]
    assert len(log) == 1 and "waited on closed #188, #187" in log[0]


def test_a16_2_no_worker_rewrites_and_the_tick_wakes_the_chief(tmp_path):
    f = make_status(tmp_path, WAIT)
    chief = Chief()
    assert tick(f, FakeGh(issues=()), chief) == "ran"
    nxt, _ = next_and_log(f)
    assert nxt == ["- Next: decide the next step (#188, #187 answered and closed)"]
    assert len(chief.prompts) == 1


def test_a16_3_one_issue_still_open_changes_nothing(tmp_path):
    f = make_status(tmp_path, WAIT)
    assert tick(f, FakeGh(issues=((187, "Question"),)), Chief()) == "waiting"
    nxt, log = next_and_log(f)
    assert nxt == [f"- Next: {WAIT}"] and log == []


@pytest.mark.parametrize("nxt", ["wait for Gian", "builder continue Phase 9 from step 4 (#12)",
                                 "check the result of #5"])
def test_a16_4_no_number_or_not_a_wait_is_unchanged(tmp_path, nxt):
    f = make_status(tmp_path, nxt)
    assert c._fix_stale_next(f, FakeGh(issues=())) is False
    assert next_and_log(f)[0] == [f"- Next: {nxt}"]


def test_a16_5_a_gh_failure_is_logged_once_and_the_tick_returns(tmp_path):
    f = make_status(tmp_path, WAIT)
    assert tick(f, FakeGh(fail=True), Chief()) in ("ran", "idle", "waiting")
    assert next_and_log(f)[0] == [f"- Next: {WAIT}"]
    lines = open(os.environ["DA_STATUS_BOARD_LOG"], encoding="utf-8").read().splitlines()
    assert len(lines) == 1 and "gh down" in lines[0]


def test_a16_n1_the_tick_fixes_next_while_a_worker_is_busy(tmp_path):
    f = make_status(tmp_path, WAIT)
    c._write_note(c.running_path(), {"agent": "builder", "pid": 4242, "started": NOW})
    assert tick(f, FakeGh(issues=()), Chief()) == "busy"
    assert next_and_log(f)[0] == ["- Next: check the builder result (#188, #187 closed)"]
