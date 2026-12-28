# Fix G48: one refused file never ends a scorecard run

Version 1.0 **APPROVED to build: Gian's ask of 28 Dec 2026 18:10 SGT** (from his first scorecard run at work, stopped
after 2 of 60 tries). Detailed ask, so no Assumptions questions. Points marked **(chat)** were added by Claude chat
after reading the code and trying it in a cloud copy, and told to Gian the same day.

**Lane: full, small (3 steps).** Gian asked for the quick fix lane. `CLAUDE.md` keeps that lane for screen-only work in
at most 3 files, and this changes logic in about 17 files. It says to use the full steps then, and Gian was told why.
**Branch `phase-g-fix-48`, cut from the newest `origin/main` after G47 is merged.** Builder: commit this spec as
`specs/fix-g-48.md` first. Plan with `## Steps`, plan review, small steps, code review (max 3 rounds, results in the
plan), ruff, smoke check. Commit subjects "G48 step N". PR into `main`; the chief merges.
Z2, Z3 and Z5 of G13 Part 0 apply. Tests run as in `builder.md`, "Full test run in batches" (twice per fix).

**Protected folders:** no step changes `ops/` or `.claude/`. **No new library. Public repo rule:** made-up data only.

## 0. Goal

On Windows another program can hold a file for a moment. The app waits a little and tries again. If one save of the
scorecard still fails, the run goes on.

AS400 comparison: a record lock with a wait time (WAITRCD). The job waits for the lock before it gives up.

## 1. Facts (read and tried 28 Dec at 2db88d5)

| # | Fact |
|---|---|
| F1 | At work, after try 2: `side.replace(...)` in `_write` (`da_scorecard_store.py`) gave `PermissionError: [WinError 5]`. It came out of `save_run` in `_all_work`, so the run ended as "error". `_guard` covers our own threads only. Which program held the file is not known (perhaps the antivirus) |
| F2 | Trial, a replace refused at one moment: the run ended early on today's code. With P1 to P3 it ended complete, 60 of 60 |
| F3 | Trial, temporary folders that cannot be deleted: all 60 tries were done, but the run ended as "error". This comes from the run's own folder in `_work` (`da_scorecard_job.py`), not only from `in_own_database` |
| F4 | **(chat)** Trial, the lock file refused at **one read**: `_is_mine` answers "not mine" and the run ends as "interrupted". P1 to P4 do not fix this |
| F5 | **(chat)** Gian's list of 9 files misses 5 that replace a file in the same way: `da_find_related.py`, `da_code_clusters.py`, `da_code_graph.py`, `da_index_builds.py`, `da_agent_links_store.py` |
| F6 | **(chat)** `da_sandbox_runner.py` cannot use the shared helper. It is copied alone into the sandbox and runs with `python -I`, standard library only |
| F7 | About 2,160 related tests pass with the trial code of P1 to P4 (not F4, F6). No test failed because of it |

## 2. Pieces

| # | Piece |
|---|---|
| P1 | **One helper, new file `src/agents/da_safe_replace.py`:** `replace_file(side, target)`. On `PermissionError` it waits and tries again, with short waits that grow, about 2 seconds in total. Then the error comes out as it is. Every other error comes out at once. The wait function is a name in the module, so tests do not really wait |
| P2 | **Use it in the 8 app files of Gian's list and the 5 of F5.** `da_index_rollback.py`: its own handling of a failed replace stays. `da_admin_audit.py`: both places. What each function writes, returns and logs does not change |
| P2a | **(chat)** `da_sandbox_runner.py` gets its own small loop with the same waits (F6), standard library only. It takes the sleep function at import, before a test can change `time.sleep` |
| P3 | **`_all_work`:** when `save_run` still gives an `OSError`, write one warning (the kind of error and the number of tries so far, no file content) and go on. The next save writes all tries again. This also covers the removal of the 21st run inside `save_run`. The last save in `_work` stays as it is: when that fails, the run shows as interrupted |
| P4 | **Temporary folders** in `in_own_database` and **(chat)** in `_work` (F3): a folder that cannot be deleted does not change the result (`ignore_cleanup_errors=True`, as `da_sandbox_try.py` does). A folder may stay in the Windows temp folder; it holds made-up data only. An error of the work itself still comes out as today |
| P5 | **(chat) Other small file steps of the same run.** (a) `_is_mine`: a `PermissionError` is tried again with the same waits. Still refused: carry on as "mine" with a warning. A missing file, or the lock of another run, still means "not mine" at once. The last clean-up in `_work` never deletes a lock it could not read as its own. (b) `job.shift_clock` in `_let_developers_go_first`: an `OSError` gives a warning, as in `_beat`. (c) At the end of `_work`, a Stop file that cannot be deleted must not keep the lock in place |

Not changed: how long a developer's click waits when all is well (no wait), the lock rules, `_guard`, and the status
file, which is written without a replace and already survives an error in `_beat`.

## 3. Screens and flows this touches

No screen changes. **Admin, AI scorecard tab:**

| Item | Mark |
|---|---|
| Run buttons, Stop, progress line, results, history, PDF, hand marks | stays |
| The end word of a run (complete, stopped, error, interrupted) | changes (value only): one refused file no longer gives "error" or "interrupted" |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not
listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code. Also
search `src/` again for `os.replace` and `.replace(` with a path: a new place joins P2.

## 4. Saved data from older versions: what still reads it

Not touched. File names, formats and folders stay the same. Gian's stopped run stays readable.

## 5. Tests (red first, `tests/test_da_g48_refused_files.py`)

- **G48-1** Given a replace that is refused twice, when `replace_file` runs, then the new content is in place.
- **G48-2** Given a replace that is always refused, then the `PermissionError` comes out after about 2 seconds of asked
  waits (counted, not waited). Given another error, then it comes out at once.
- **G48-3** Given a run of 60 where the replace is refused twice at one save, then it ends complete with 60 tries.
- **G48-4** Given a run where every replace is refused during one try, then it ends complete, all 60 tries are in the
  file, and the log has one warning for that save.
- **G48-5** Given only the last save fails, then the page shows the run as interrupted, with its tries, and the lock is
  free.
- **G48-6** Given a temporary folder of a try, and the one of the run, that cannot be deleted, then the run ends
  complete with the same results.
- **G48-7** Given the lock file refused at one read, then the run goes on. Given the lock of another run, or no lock,
  then it still ends as interrupted.
- **G48-8** Given P5 (b) and (c) refused, then the run goes on, and at the end the lock is free.
- **G48-9** Given all of `src/`, then only `da_safe_replace.py` and `da_sandbox_runner.py` replace a file by
  themselves. A made-up new file that does it fails the test.
- **G48-10** Given the runner in its own process, then it still imports nothing of the app, and a refused replace of
  `results.json` is tried again, also when the test under it changed `time.sleep`.

No existing test changes, except one that compares the app version or the "Current phase" lines.

## 6. Steps (suggested)

1. P1, P2, P2a with G48-1, 2, 9, 10.
2. P3 to P5 with G48-3 to G48-8.
3. `APP_VERSION` to "G48" and "Current phase" in `CLAUDE.md`. Checks, code review, PR.

## 7. Acceptance

- G48-1 to G48-10 pass on the laptop (Windows) and on GitHub. Full tests green, ruff clean, smoke check passes.
- The PR says: the tests play a refused file. Only the run at work proves it with the real program that holds files.

## 8. Check by Gian

After G49 is merged too: see the work test in `fix-g-49.md`.

## 9. Not in this fix

Finding out which program holds the file, moving the data folder, and going on with a run that was stopped.

## 10. Added after the approval: option A of issue #245 (Gian, 28 Dec 2026 23:00 SGT)

The builder found three more places where one refused file still hurts a run. Gian chose option A: fix them here.
This replaces the words "the lock rules" and "the status file" in the list "Not changed" of section 2, only for a
file that is refused. When all is well, nothing changes.

| # | Piece |
|---|---|
| P6 | A refused **read** of the status file or of the lock file is tried again with the same waits (`read_status` and `running_since`). The scorecard page reads both through these two functions, and the other Admin jobs share them, so those also wait up to 2 seconds before they give today's answer |
| P7 | `set_fields` (scorecard only) writes nothing when there is no status to add to, so the start time of the run is never lost |
| P8 | At the end of a run a refused **delete** of the lock file is tried again with the same waits |

- **G48-11** Given the status file refused at one read, by the run or by the page, then a run of more than 30 minutes
  still ends complete with 60 tries. The same when the run is refused for longer than the waits.
- **G48-12** Given the lock file refused at one read by the page, then the page still shows the run as running.
- **G48-13** Given the lock file refused at one delete at the end, then the lock is free.
