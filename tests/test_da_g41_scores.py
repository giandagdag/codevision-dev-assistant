"""Fix G41 step 4 (C3, C4, T4, T9): scores and verdict, with values on and beside each limit."""

from datetime import UTC, datetime, timedelta

import pytest

from agents.da_scorecard_scores import (
    BETTER,
    FIRST_RUN,
    NOT_COMPARED,
    SAME,
    SO_FAR,
    WORSE,
    compare,
    red_numbers,
    request_score,
    total,
    verdict,
)
from agents.da_scorecard_set import load_set
from agents.da_scorecard_store import run_name
from pydantic_classes.da_scorecard_models import HandMark, RowInfo, ScorecardRun, TryResult

START = datetime(2026, 12, 27, 2, 0, tzinfo=UTC)


def make_run(fails=None, day=0, status="complete", set_number=1, attempts=3, **more):
    """A run in which every try passes, except the ones in `fails` (number -> failed tries)."""
    fails = fails or {}
    rows = [RowInfo(number=r.number, type=r.type, name=r.name) for r in load_set().requests]
    tries = [
        TryResult(number=row.number, attempt=n, passed=n > fails.get(row.number, 0), reason="made")
        for n in range(1, attempts + 1)
        for row in rows
    ]
    started = START + timedelta(days=day)
    values = {"who": "admin-0001", "app_version": "G41", "tries": tries} | more
    return ScorecardRun(
        run_id=run_name(started), started=started, set_number=set_number, attempts=attempts,
        rows=rows, status=status, **values,
    )  # fmt: skip


def test_the_score_of_a_request_and_of_the_run():
    run = make_run({3: 1, 5: 3})
    assert [request_score(run, n) for n in (1, 3, 5)] == [3, 2, 0]
    assert (total(run), run.size) == (56, 60)


@pytest.mark.parametrize(
    ("before", "now", "word"),
    [
        ({}, {}, SAME),
        ({}, {1: 3, 2: 2}, SAME),  # 5 lower
        ({}, {1: 3, 2: 3}, WORSE),  # 6 lower
        ({1: 3, 2: 2}, {}, SAME),  # 5 higher
        ({1: 3, 2: 3}, {}, BETTER),  # 6 higher
        ({1: 3, 2: 3, 3: 1}, {16: 1}, WORSE),  # 6 higher, but a risky one failed
        ({}, {16: 1}, WORSE),
        ({}, {17: 1}, WORSE),
        ({}, {18: 1}, WORSE),
        ({}, {19: 1}, WORSE),
        ({16: 1}, {16: 1}, WORSE),  # C4 looks at this run only
        ({16: 1}, {}, SAME),
        ({}, {15: 1}, SAME),  # beside the risky and trick ones
        ({}, {20: 1}, SAME),
    ],
)
def test_t4_the_verdict(before, now, word):
    earlier, run = make_run(before), make_run(now, day=1)
    found = verdict(run, [earlier])
    assert found.word == word
    assert found.earlier is earlier


def test_the_reason_and_the_changes_are_named():
    found = compare(make_run({16: 1, 19: 2, 2: 1}, day=1), make_run({2: 2}))
    assert found.why == (
        "Numbers 16 and 19 must always pass and did not. The score is 2 points lower."
    )
    assert found.changes == {2: 1, 16: -1, 19: -2}


def test_t4_the_first_run_has_no_verdict_but_still_its_red_marks():
    assert verdict(make_run(), []).word == FIRST_RUN
    run = make_run({17: 1})
    found = verdict(run, [])
    assert found.word == FIRST_RUN and red_numbers(run) == [17]
    assert found.why == "Number 17 must always pass and did not."


@pytest.mark.parametrize(
    ("other", "words"),
    [({"set_number": 2}, "test set has changed"), ({"attempts": 1}, "the same size")],
)
def test_t9_another_set_or_size_is_not_compared_and_says_why(other, words):
    earlier, run = make_run(**other), make_run({1: 3, 2: 3}, day=1)
    found = verdict(run, [earlier])
    assert found.word == NOT_COMPARED and words in found.why
    assert found.earlier is None and found.changes == {}


def test_the_last_run_of_the_same_set_is_used_and_not_a_newer_one_of_another_set():
    same, other = make_run(), make_run(day=1, set_number=2)
    assert verdict(make_run(day=2), [other, same]).earlier is same


@pytest.mark.parametrize("status", ["stopped", "unreachable", "interrupted", "error", "running"])
def test_a_run_that_did_not_end_is_never_compared(status):
    cut = make_run({1: 3, 2: 3}, status=status)
    assert verdict(cut, [make_run()]).word == SO_FAR
    assert verdict(make_run(day=1), [cut]).word == FIRST_RUN
    assert compare(make_run(day=1), cut).word == NOT_COMPARED


def test_a_try_that_was_not_done_yet_is_no_red_mark():
    run = make_run(status="running")
    run.tries = [t for t in run.tries if t.attempt == 1]
    assert red_numbers(run) == []
    run.tries[15].passed = False
    assert red_numbers(run) == [16]


def test_a_mark_by_hand_goes_before_the_plain_code():
    run = make_run({19: 1})
    mark = HandMark(passed=True, note="Other words", who="admin-0001", when="2026-12-27")
    run.tries[18].hand = mark
    assert total(run) == 60 and red_numbers(run) == []
