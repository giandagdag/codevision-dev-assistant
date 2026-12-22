# Phase A fix 16: the tick rewrites a Next line that waits on closed questions

Version 1.0 APPROVED, 19 Dec 2026 22:31 SGT (Gian: "Yes go ahead"). Written in the project chat.
Queued right after Fix G27. Tiny fix (1 to 2 steps).

Branch `phase-a-fix-16` **already exists on origin** (made by Claude chat on 19 Dec, from
`auto/phases-7-10` after PR #186): it holds this spec, the `ops/chief_tick.py` edit (N1 to N3,
same route as A15, issue #185 option A) and a one-line wording update in `tests/ops/test_ops_a15.py`.
Builder: `git fetch origin`, check out `origin/phase-a-fix-16`, merge the newest
`origin/auto/phases-7-10` into it (never rebase), then plan with `## Steps`, plan review, write the
tests, code review, full test batches, ruff, smoke check. Commit subjects "A16 step N". Open the PR
with `chief_tick.py pr`. **This fix changes the team's machinery: Gian merges it, not the chief.**
Checked by Claude chat in the cloud: ruff clean, all 727 tests in `tests/ops` pass.

## 1. Why

| When | What happened |
|---|---|
| 19 Dec 12:25 and 14:00 (#183) | Next kept saying "wait for Gian on #183" after #183 was answered and closed; board red |
| 19 Dec 21:51 (#187, #188) | The chief closed both issues itself, but left Next on "wait for Gian on #188 and #187"; board red. A15 P6 did not help: it only rewrites Next when the tick is the one closing the issue |

Not a stall (with no open question the tick still wakes the chief), but the board shows WAITING FOR
YOU while the team works, and Gian checks in for nothing.

## 2. What we build

| # | Piece |
|---|---|
| N1 | **`_fix_stale_next(status_file, gh)`** in `ops/chief_tick.py`, run at every tick right after the job-queue check (also while a worker is busy) and before the waiting check. If the single `Next:` line says to wait for Gian (`wait for Gian`, any case) and names one or more `#N`, and **none** of those issues is open (`answers.open_issue_numbers`), rewrite it: worker running: `check the <agent> result (#N closed)`; no worker: `decide the next step (#N answered and closed)`. One Log line `Next rewritten: waited on closed #N`. If any named issue is still open, change nothing |
| N2 | **P6 uses N1.** `_close_answered` keeps closing the issue, and its own Next rewrite is replaced by a call to `_fix_stale_next`, so both orders (chief closes first, tick closes first) end the same way |
| N3 | A `gh` failure in N1 is logged once and never stops the tick |

**Protected folders:** changes `ops/chief_tick.py` and its tests only. No change to `.claude/`,
`ops/safety_hook.py`, settings, the usage guard or merge rules.

## 3. Saved data from older versions

None.

## 4. Acceptance (fake gh, no network)

| ID | Given / When / Then |
|---|---|
| A16-1 | Given `Next: wait for Gian on #188 (x) and #187 (y)`, both closed, builder running: Next becomes `check the builder result (#188, #187 closed)` and one Log line is added |
| A16-2 | Same, no worker running: Next becomes `decide the next step (#188, #187 answered and closed)`, and the tick then wakes the chief (not `waiting`) |
| A16-3 | Given #188 closed and #187 still open: Next is unchanged and the tick returns `waiting` |
| A16-4 | Given a Next line with no `#N`, or one that does not say wait for Gian: unchanged |
| A16-5 | Given a gh failure: one log line, Next unchanged, the tick still returns |
| A16-6 | The A15 tests pass with N2 in place (A15-6b now expects the A16 wording `check the builder result (#33 closed)`) |
| A16-7 | Full test batches green, every ops test green, ruff and smoke check pass |

## Work-test line for Gian (after merge)

After he answers a needs-gian question, the board turns green at the next tick, whoever closed the
issue.
