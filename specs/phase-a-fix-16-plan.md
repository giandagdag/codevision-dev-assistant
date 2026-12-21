# Plan: Phase A fix 16 (stale Next line waiting on closed questions)

Spec: `specs/phase-a-fix-16.md`. Branch `phase-a-fix-16`. The code (N1 to N3) was already put on the
branch by Claude chat in `ops/chief_tick.py` (`_fix_stale_next`, `_fix_stale_next_safely`, the call
in `_close_answered` and in `_tick`). This run merges `auto/phases-7-10`, adds the missing tests and
checks everything.

## Steps

1. **Merge and spec.** Merge `origin/auto/phases-7-10` (done, no conflicts). The spec is already
   at `specs/phase-a-fix-16.md`. Proof: `git log` shows the merge.
2. **Tests A16-1 to A16-5** in `tests/ops/test_ops_a16.py` (fake gh). A16-6: `tests/ops/test_ops_a15.py`
   passes unchanged. Callers of `_fix_stale_next`: `ops/chief_tick.py:417` (tick, needs no change),
   `:517` (`_close_answered`, needs no change); both are covered by the A15 and A16 tests.
   Proof: `pytest tests/ops/test_ops_a16.py tests/ops/test_ops_a15.py` (24 pass).
3. **Checks.** Five test batches, ruff, smoke check, code review, PR with `chief_tick.py pr`
   (Gian merges it).

Plan review round 1 (1 Must fix, fixed): step 1 also updates "Current phase" in CLAUDE.md (done).
Should fix items done: the A16-5 test checks exactly one board-log line; a tick-level test covers
"fix Next while a worker is busy". Callers corrected: `_fix_stale_next` is called by
`_fix_stale_next_safely` (`chief_tick.py:523`, called from the tick at `:417`) and by
`_close_answered` (`:517`, called from `_wake_for_answer` at `:490`); none needs a change.

Red first: with `ops/chief_tick.py` taken from `origin/auto/phases-7-10` (old code), the new test
file gave `6 failed, 2 passed` (AttributeError: no `_fix_stale_next`; Next left unchanged). With the
branch code: `25 passed` (A16 plus A15; the 24 in step 2 was before two tests were added). If code review finds a problem in `ops/chief_tick.py`,
it is reported to Gian, because workers do not edit protected `ops/` code.

## Test results (full batches, 21 Dec)

| Batch | Passed | Failed | Skipped |
|---|---|---|---|
| 1 `tests/ops` | 735 | 0 | 0 |
| 2 `tests/test_da_a*.py` | 928 | 0 | 1 |
| 3 `tests/test_da_[b-f]*.py` (one run, 952 s) | 1036 (+2 xpassed) | 0 | 0 |
| 4 `tests/test_da_[g-q]*.py` | 1491 | 0 | 1 |
| 5 `tests/test_da_[r-z]*.py tests/test_d[!a]*.py` (the other two globs match no file) | 1823 | 0 | 0 |

Ruff: all checks passed. Smoke check: passed.

## Code review round 1

Must fix (batch counts missing in the plan): fixed by the table above. Two Should fix items touch
the protected `ops/chief_tick.py` and go to Gian in the PR body: (a) the check matches only the
spelling "wait for Gian", not "waiting for Gian", which the board also shows red for; (b) a Next
line naming only a PR number (`wait for Gian to merge PR #207`) would be rewritten, because PRs
are not open issues.
