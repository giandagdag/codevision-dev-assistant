# Fix G43: two slow test spots (tests only)

Version 1.0 **APPROVED by Gian, 26 Dec 2026 (after the findings in `claude/faster-tests-findings-2026-12-26.md`).
Queued after Fix G44** (27 Dec, Gian: G44 runs first; before that it was after G42).

**Lane: full, small. Branch `phase-g-fix-43`, cut from the newest `origin/main` after G44 is merged.** Builder:
commit this spec as `specs/fix-g-43.md` first. Plan with `## Steps`, plan review, small steps, code review (max 3
rounds, results in the plan), ruff, smoke check. Commit subjects "G43 step N". PR into `main`; the chief merges.
Z2, Z3 and Z5 of G13 Part 0 apply. Tests run as in `builder.md`, "Full test run in batches" (twice per fix).

**Public repo rule:** made-up data only.
**Protected folders:** no step changes `ops/` or `.claude/`. **No new library.** pytest-xdist is not part of this fix.

## 0. Goal

A shorter full test run, with every check that exists today still there. Nothing in `src/` changes.

AS400 comparison: run the batch job once and check its spooled file eight times, not eight runs of the same job.

## 1. Facts (read and measured 26 Dec at 166f544)

- `tests/test_da_smoke_check.py` took 240 seconds on the laptop. Eight tests named `test_fake_provider_prints_...`
  each run the same smoke check with the same settings, and only read different lines of its text.
- Six browser calls send a map event with `page.evaluate(... .emit('tap'))` and give the whole map object back by
  accident. Playwright then copies it, which takes many seconds. G31 corrected the same mistake in its own test
  (parked item G31-b).
- Tried in a cloud copy (Linux): the three test files together went from 298 to 97 seconds, three runs.

## 2. What changes

| # | Change |
|---|---|
| A1 | `test_da_smoke_check.py`: the 8 `test_fake_provider_prints_...` tests share one result (exit code and text). Each keeps **all** its own assert lines, unchanged |
| A2 | The shared run happens **inside a normal per-test fixture**, on first use, and is then kept for the file. Not a `scope="module"` fixture: that would run before the safety fixtures of `tests/conftest.py`, and a rejected reply could land in the real `logs/` |
| A3 | A run that raises an error is not kept, so the next test tries again and fails for itself. Any test must also pass when run alone |
| A4 | These keep their **own** run: `test_successful_run_never_touches_the_real_database`, `test_runs_twice_in_a_row_and_cleans_up`, `test_understand_items_use_the_fake_script_whatever_the_provider`, and the tests with wrong settings |
| B1 | Put the call in braces, so it gives nothing back: `() => { ....emit('tap'); }`. Places: `test_da_capability_map_browser.py:168, :176, :197, :201` and `test_da_admin_screens_browser.py:158, :188` |
| B2 | Search all of `tests/` for other `evaluate` calls that give a cytoscape object back, and correct those too. Reading a number or a list is fine |
| B3 | Remove the two `xfail` marks in `test_da_capability_map_browser.py` (CI-1a, CI-1b). Today they hide a real failure of these two tests. The big copy may be what crashed the browser tab on GitHub (not proven) |
| B4 | If "Target crashed" comes back on GitHub in this branch, put the mark back on that one test only, and write the run number in `specs/parked-items.md`. Any other failure is a real one: find the cause, no mark |

## 3. Screens and flows this touches

None. No screen, button, field or saved value changes. Every screen **stays**.
Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not
listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

## 4. Saved data from older versions: what still reads it

Not touched. No table, file format or setting changes.

## 5. Steps (suggested)

1. Part A. Write the time of the file before and after in the plan.
2. Part B, with the times before and after. Close G31-b in `specs/parked-items.md`, and CI-1a and CI-1b if B3 holds.
3. Checks, code review, PR.

## 6. Acceptance criteria (Given / When / Then)

- G43-1 Given the 16 smoke check tests, when the file runs, then the same 16 tests pass, with no assert line
  removed or weakened (the reviewer compares old and new).
- G43-2 Given one wrong line in the smoke check's text (tried by hand, not committed), when the file runs, then the
  test that reads that line fails and the others still pass.
- G43-3 Given any one of the 8 tests, when it runs alone, then it passes.
- G43-4 Given a laptop run of the smoke check file, then it takes clearly less than before. The target is about 2
  minutes less than 240 seconds. Missing the target is written in the plan and does not block.
- G43-5 Given the map tests, when they run 5 times in a row on the laptop, then all pass without an `xfail` mark.
- G43-6 Given the branch, when `git diff --stat origin/main` is read, then only `tests/` and `specs/` changed.
- Full tests green on the laptop and on GitHub, ruff clean, smoke check passes.

## 7. Not in this fix

Parallel test runs (GitHub or laptop), the FLAKY line fix that they need, and the other slow browser tests.

## Work-test lines for Gian

None. Nothing changes in the app.
