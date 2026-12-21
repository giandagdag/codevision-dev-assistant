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
branch code: `25 passed` (A16 plus A15). If code review finds a problem in `ops/chief_tick.py`,
it is reported to Gian, because workers do not edit protected `ops/` code.
