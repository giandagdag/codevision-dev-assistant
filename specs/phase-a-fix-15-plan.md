# Plan: Phase A fix 15 (`chief_tick.py pr`, close answered questions)

Spec: `specs/phase-a-fix-15.md`. Branch `phase-a-fix-15`, from `auto/phases-7-10`.
Files touched: `ops/chief_tick.py`, `.claude/agents/builder.md`, `.claude/agents/chief.md`,
`tests/ops/test_ops_chief_tick.py` (or a new `tests/ops/test_ops_a15.py`). Nothing else.
Protected files (`ops/safety_hook.py`, `.claude/settings*.json`, usage guard) stay untouched.

## BLOCKED (plan review 1, 19 Dec): WAITING on a needs-gian issue
`ops/safety_hook.py:25` makes `ops/` and `.claude/` protected folders: a worker cannot edit
`ops/chief_tick.py` or `.claude/agents/*.md`. Steps 1 to 3 all need those edits, and only the tests
under `tests/ops/` are open to a worker. The spec does not say who makes the protected edits. Until
Gian answers, no code step is built. Also from the review, to apply once unblocked:
- Drop the plan to try `chief_tick.py pr` for A15's own PR (spec: opened the old way).
- Step 1 `Callers:` main() `chief_tick.py:996`, `__main__` at :1077, tests that call `c.main([...])`:
  none change, only the `else:` at :1067 becomes `elif args.cmd == "merge"`.
- Step 2: fakes in `tests/ops/test_ops_fix4_answers.py:40` and `test_ops_fix7_standing_orders.py:48`
  raise on unknown gh calls, so tick-with-answer tests that take the close path need `issue comment` and
  `issue close` taught to them. Use `status_board.read_running` (key `agent`), no new reader.
- Step 3: also update `chief.md:150` ("PR into auto/phases-7-10, merge helper") to name `pr`.
- Resolve a relative `--body-file` against `ROOT`; put the gh error text in "not pushed"; run the
  text test red before editing the .md files.

## Callers checked
- `main()` in `ops/chief_tick.py:996` is the only place that adds sub-commands; a new `pr` sub-command
  is added next to `merge`. The `else:` branch at line 1067 currently means "merge", so I change it
  to `elif args.cmd == "merge"` plus the new `pr` branch (no other caller of that branch).
- `_wake_for_answer` (`chief_tick.py:433`) is called only from `tick` (line 388). Its return value
  (`result`) does not change. Tests that call `tick` with an answer: no change in result, only extra
  `gh` calls after `ran`; the existing `FakeGh` returns a fake URL for unknown calls, so it keeps working.
- `run_gh`, `MergeRefused`, `MERGE_BASE` are reused, not changed.
- `.claude/agents/*.md` text: only `chief.md:112` and `:144` name `merge`; builder.md has no PR command yet.

## Steps

### Step 1: `open_pr` and the `pr` command (P1, P2, P3; A15-1 to A15-6)
- Add `open_pr(head, title, body_file, gh=run_gh) -> str` after `merge_pr`. It raises `MergeRefused`
  (already caught in `main` and printed as `Refused: ...`).
- Order of checks (no write before all pass): head prefix (`phase-`, `auto/phase-`, `upgrade-`; not
  `main` or `MERGE_BASE`); body file resolves inside `ROOT / "logs"`, exists, non-empty; branch on
  origin via `gh api repos/{owner}/{repo}/branches/<head>` (any gh error means "not pushed":
  `Refused: branch <head> is not pushed`); open PR list for the head: if one exists return
  `already open: <url>`; else `gh pr create --base MERGE_BASE --head ... --title ... --body-file ...`.
  A `RuntimeError` from the create call becomes `MergeRefused("gh pr failed: ...")`.
- `ROOT` is read at call time so tests can point it at a tmp dir (monkeypatch `c.ROOT`).
- `main`: sub-parser `pr` with `--head`, `--title`, `--body-file`; prints the result.
- Tests (tests/ops, fake gh, no network), red first: A15-1 to A15-6 as parametrized cases (refused
  heads, body outside logs/missing/empty, not pushed, gh failure, duplicate PR, success call shape).
  Run the new test file before the code and paste the failing result here.
- Proof: new tests pass, existing ops tests pass, ruff clean.

### Step 2: the tick closes an answered question (P6; A15-6b)
- In `_wake_for_answer`, after `result == "ran"` and `answers.remember`, call a new helper
  `_close_answered(number, status_file, gh, now)` inside try/except that logs once with
  `status_board.log_failure` and never raises.
- Helper: worker launched = `running_path().exists()`; `Next:` mentions `#N` = any `#N` (word end) in
  `stall.next_lines(...)[0]`. Act only if (launched or Next no longer mentions #N) and issue N is still
  open (`answers.open_issue_numbers`). Then `gh issue comment N --body "Closed by the tick: the chief
  acted on this answer (A15)."` and `gh issue close N`. If launched and Next still waits on #N, set
  Next to `check the <agent> result (answer to #N acted on)` with `status.set_next`; the agent name
  comes from `running.json` (read via the existing running-file reader; I will Grep for its name in
  this step before coding). If not launched and Next still mentions #N: do nothing.
- Callers: `_wake_for_answer` only. Tests: three cases from A15-6b (launched with wait, nothing
  launched, gh failure on close), red first.
- Proof: the three tests pass; the existing answer/stall tests pass.

### Step 3: instructions and text test (P4, P5; A15-7)
- `builder.md`: at the end, write the PR body to `logs/pr-body-<branch>.md` and run
  `.venv/Scripts/python ops/chief_tick.py pr --head <branch> --title "..." --body-file logs/pr-body-<branch>.md`;
  never `gh pr create`. Add the same rule to the Never list.
- `chief.md`: list `pr` next to `merge` (line 112); add "a branch built and pushed with code review
  passed but no PR: open it with `pr` before any `needs-gian`; a refused `pr` goes to `needs-gian` with
  the refusal text". CLAUDE.md untouched.
- Text test: both files contain `chief_tick.py pr` and neither contains `gh pr create` as an
  instruction (a "never gh pr create" sentence is allowed; the test checks the instruction forms).
- Proof: text test passes.

### After step 3
Five-batch full pytest, ruff, smoke check; code review (max 3 rounds); push; write the PR body to
`logs/pr-body-phase-a-fix-15.md`. Opening the PR: A15 is not merged yet, so `chief_tick.py pr` is not
on `auto/phases-7-10`; but it exists on this branch, so I can try it from here. If refused, I write
the note and Gian or Claude chat opens it.

## Run limit
At most 3 plan steps per run, so all three fit in this run; code review follows.
