# Fix G44 plan: never start a second worker while the first one is still alive

Spec: `specs/fix-g-44.md` (v1.0, approved 27 Dec). Branch `phase-g-fix-44`, cut from `origin/main` at 1541032 (the merge of G42, PR #234).
Four steps, commit subjects "G44 step N". The builder does steps 1, 2 and 4. **Claude chat does step 3**, because builders cannot edit `ops/`. The PR goes into `main` and **Gian merges it, not the chief**. No new library, no app change, no setting.

## Checks at branch start

**Green before the start (Z1).** The last merged PR is #234 (`phase-g-fix-42`). `ops/ci_failures.py phase-g-fix-42` at cb066ee: pull_request run 52097394119 success, push run 52097345083 success. No laptop baseline is needed.

**Board check (spec section 3).** Both listed items exist: the WORKING line is `status_board.top_line` (`ops/status_board.py:449-454`), the Log rows are in `build_body` (`:528-529`, cut at 160 characters). The longest normal vanished line (two pids, two reasons, date in front) is about 135 characters, so the board shows it whole. Everything else on the board stays. That includes a damaged `running.json`: the board shows no worker for it, as today (`test_ops_status_board.py:326`), while the tick says "busy". The issue of W6 then appears in the list of questions.

**Facts of spec section 1, checked against the ledger and the logs.** The worker note is no longer on disk (the start of this builder removed it); its first line is in STATUS.md.
- The three "vanished" ledger lines (12:51, 13:21, 13:51) are there, as the spec says, and one of 14 Nov.
- **New:** the builder of 13:51 ended normally at 18:50, with a reply file (`20261227-105037-builder.json`) and a ledger line "ok". So its runner lived for 5 hours, started by the same code. The three others were gone at their first tick, at most 30 minutes after their start. The cause is therefore not something that always happens. What it is stays unknown.
- Nothing in the logs names what ended the runners. The logs record no process ids. That is what W10 adds.

## Open question for Gian

**ANSWERED #236 (27 Dec): option A, only the pretend worker of these two tests changes. Two more old tests need the same change as `test_af6`.** Spec section 5 says which old tests change "and no others", but W9 also breaks these two. In both, the fake says "alive" for ever, also after the stop, so the tick must now answer "busy" and keep the note:
- `test_ops_stall.py:114` `test_vanished_and_over_time_workers_are_checked_too[over-time]`
- `test_ops_fix4_running.py:69` `test_the_line_is_gone_when_a_worker_ran_over_time`

Recommended (A): only the fake changes, it says "gone" after the stop, and the asserts stay. They were changed in step 4, after the answer.

## Choices this plan makes where the spec leaves room

1. **How the tests look at Windows.** The spec names the Windows calls exactly (W4), so the tests replace `ctypes.WinDLL` and `ctypes.get_last_error` with fakes and set `sys.platform`. The tests then do not depend on the inside of `chief_tick.py`.
2. **A gh failure at the 3rd unreadable tick.** The tick still says "busy", and the next tick tries again. `open_gian_issue` already refuses a second open issue with the same title, so there is still one issue. Without this a single failed `gh` call would leave the team busy and nobody told.
3. **`stop` by hand does not look again after the stop.** W9 speaks of the time limit only, and `test_af12` (which must not change) has a worker that says "alive" for ever and expects "stopped builder". Known limit: when a stop by hand fails, the note is gone and the next tick can start a worker. Told to Gian in #236 and in the PR.
4. **`CLAUDE.md` changes too** (the three "Current phase" lines). Spec section 7 does not list it, but the house rules ask for it in every fix. Nothing else in that file changes.
5. **`tests/ops/conftest.py` gets a `Popen` that raises, and `PIPE`.** It is the safety net that stops a test from starting a real process. Today it covers `subprocess.run` only, and W1 moves the start of claude to `Popen`.
6. **Known limit, accepted.** While the note is unreadable, the tick can still rewrite a stale "wait for Gian on #N" line (`_fix_stale_next`, `chief_tick.py:544`) to "decide the next step", as if no worker runs. No worker starts from it, because the tick says "busy".
7. **Off Windows some fakes do not exist.** `ctypes.WinDLL` and `ctypes.get_last_error` are missing on Linux, so the tests set them with `raising=False`.

## What step 3 must offer (the tests of step 2 rely on this)

| Piece | Name and behaviour |
|---|---|
| W1 | `real_launcher(prompt, agent="chief", platform=None, on_start=None)`. It starts claude with `subprocess.Popen(...)`, looked up on `chief_tick.subprocess`, then calls `on_start(process.pid)`, then `communicate()`. When `on_start` raises, it stops the process it just started and lets the error go on, so `run_worker` writes the end message. How it stops it: `stop_tree(process.pid)` on Windows, the process's own `process.kill()` elsewhere. Never the runner's group there: that would end the runner before it writes the end message |
| W2, W3 | `run_worker` gives `on_start=` to the launcher **only when `running.json` exists**. Without a note it calls `launcher(prompt, agent)` as today (three old tests rely on it). `claude_pid` is saved with `_write_note` |
| W3 | No pid after 30 seconds: the launcher is not called, and `worker_done.json` has an exit code other than 0 and the reason in `crash`, with the word "pid" in it |
| Waiting | W3 and W9 wait with `time.sleep` and measure with `time.monotonic` or by counting. The tests replace both, so no test really waits |
| W4 | `pid_state(pid, platform=None)` returns "alive", "gone" or "unknown". `pid_alive(pid, platform=None)` is "not gone". Both use one helper, `pid_check(pid, platform=None)`, which returns the state and the reason for W10. `ctypes` is imported and `WinDLL` is called inside the function (Linux has no `WinDLL`), and the exit code is read through `ctypes.byref`, as today |
| Fakes | The `alive` argument of `tick`, `check_queue`, `stop_worker` and `read_running` stays a function that returns True or False: False means "gone" with the reason `no such process`. When `alive` is given, the real process list is never asked. `killer` stays a function that gets one value, the pid to stop: first the runner, then claude, and never a pid that is "gone" |
| W6 | `ops/state/unreadable_note.json`. The tick passes `gh` to `check_queue` as a new argument with a default, because `test_ops_stall.py:88` calls it without. A `running.json` that does not exist also sets the count back |
| W7 | A `worker_done.json` that is there still gives "already finished", before the unreadable note is looked at. The text of `stop` contains "no process" and "pid" |
| W8, Linux | `stop_tree(pid, platform=None, run=None, killpg=None, group=None)`: off Windows it ends the group `group or pid`. For claude the tick and `stop` pass `group=<runner pid>`, but only to `stop_tree` itself: a `killer` that is given gets the pid alone. On Windows `group` is not used |
| W9 | At most 10 seconds of waiting. The title is "G44: a worker over the time limit could not be stopped". A gh failure goes to the board log and the tick still says "busy". STATUS.md does not change, so there is no new Log line every 30 minutes |
| W10 | `runner 4242 gone (no such process), claude 5151 gone (exit code 1)`, or `claude pid not saved`, or `runner pid not saved`. `stop` on a worker that is gone writes the same line. Off Windows the reason is `no such process` |

## Callers

| Changed piece | Used at | Needs a change |
|---|---|---|
| `real_launcher` | `chief_tick.py:977` (`run_worker`), `:1148` (`tick --launch`) | `:977` yes (W2); `:1148` no, it must not get the callback |
| | tests: `test_ops_chief_tick.py:207`, `:387`, `:579-580`, `:596`, `test_ops_status_board.py:506`, `:512` | yes, the fake under it becomes `Popen` |
| | test: `test_ops_background.py:178` (replaced by a function with two arguments) | no, there is no note, so no callback |
| `run_worker` | `chief_tick.py:1161` | no |
| | tests: `test_ops_background.py:161`, `:172` | no, there is no note |
| `pid_alive` | `chief_tick.py:1007`, `:1072`, `:1144` (board) | the first two use `pid_check` (W10); the board no |
| | tests: `test_ops_background.py:436-437` | no |
| `stop_tree` | `chief_tick.py:967`, `:1007`, `:1066` | `:967` no; the other two pass the group |
| | tests: `test_ops_background.py:427-431`, replaced at `:328` | no, `group` has a default |
| `check_queue` | `chief_tick.py:416`, `test_ops_stall.py:88` | `:416` passes `gh`; the test no |
| `stop_worker` | `chief_tick.py:1163`, tests `test_ops_background.py:298`, `:303`, `:309`, `:337`, `test_ops_fix4_running.py:79` | no |
| `read_running` | `status_board.py:625` (`gather`); the tests reach it through `gather` (`test_ops_status_board.py:114`, `test_ops_fix7_standing_orders.py:147`) | no, same arguments |
| `running.json` | read at `chief_tick.py:511`, `:544`, `:948`, `:1011`, `:1067`, `status_board.py:566`; existence only at `:573`, `:609` | `:1011`, `:1067` and the board yes; the others only use `agent` or the existence, no |

Every one of these is on the team's own side. Nothing in `src/` uses them.

## Touch list (Z3)

| Step | Files |
|---|---|
| 1 | `specs/fix-g-44.md`, this plan, `CLAUDE.md` |
| 2 | `tests/ops/test_ops_background.py`, new `tests/ops/fake_claude.py` (the pretend claude process, used by three test files), `tests/ops/conftest.py`, `tests/ops/test_ops_chief_tick.py` (4 fakes), `tests/ops/test_ops_status_board.py` (1 fake), this plan |
| 3 (Claude chat) | `ops/chief_tick.py`, `ops/status_board.py` |
| 4 | `docs/automation.md`, this plan; `test_ops_stall.py` and `test_ops_fix4_running.py` after the answer on #236 |

**Not in any commit:** `docs/*.png` that older browser tests rewrite, `ops/work_queue.json`, the stray `specs/parked-items.md.add`.

## Steps

1. **Spec, plan, plan review.** The checks above. Proof: the plan reviewer says 0 Must fix.
2. **The tests, pushed red.** G44-1 to G44-11 in `test_ops_background.py`. The old tests that change on purpose, exactly as spec section 5 lists them: the damaged note is now "busy" (renamed to say so), the fake of `test_af6` says "gone" after the stop, and the fakes under `real_launcher` replace `Popen`. Proof: the run of these three files is pasted below; every failure is one of these tests, and all other tests in `tests/ops` still pass. Then the `needs-gian` issue "G44: Claude chat must now edit ops/ (step 3)", and the run ends. No PR.
3. **Claude chat: W1 to W11** in the two `ops/` files. Also the `Launcher` type line (`chief_tick.py:93`), because `run_worker` can now pass `on_start=`. Tried in the cloud first with Python 3.14 against this branch's tests, then put on the laptop **only while no worker runs**, because the next tick uses the new code at once. The chief commits the two files alone, subject "G44 step 3: one worker at a time (ops)". Proof: the tests of step 2 are green. Expected red until #236 is answered: the two tests named there.
4. **Docs, full checks, code review, PR.** `docs/automation.md`: what "vanished" means now, the second pid, the unreadable note, the failed stop, and `stop`. Then the 5 test batches (a second time before the PR only when source or tests changed after the first), ruff, the smoke check, code review (max 3 rounds) and the PR. A finding in `ops/` goes to Claude chat through a `needs-gian` issue. The PR body says that Gian merges it, and holds the check after the merge (spec section 7, last line). Gian or Claude chat does that check on the laptop during the next builder run: `ops/state/running.json` holds both pids, and a tick during a long test batch leaves the builder alone. Proof: the counts below and a green GitHub run.

## Test coverage of the spec

| Spec | Test |
|---|---|
| W5, G44-1 | runner gone and claude alive, and the other way round: "busy", note kept, Log unchanged, no chief |
| W10, G44-2 | both gone, with the reasons read from the fake Windows calls |
| W4, G44-3 | errors 5 and 87, exit codes 259 and 1, a failed `GetExitCodeProcess`; the tick with an unknown claude |
| W6, G44-4 | not JSON, not an object, cannot be opened; the count; the good read; a failed gh; the end message first |
| W8, G44-5 | both alive; only claude alive; the Linux group; `stop` by hand |
| W9, G44-6 | still there: "busy", note kept, one issue in two ticks; gone after a few seconds: recorded |
| W1, W3, G44-7 | launch first; runner first; no pid at all; saving claude's pid fails |
| W2, G44-8 | the chief's foreground run with the real launcher and a fake `Popen` |
| Section 4, G44-9 | a note without `claude_pid`: "busy", vanished, over the limit, the board |
| W7, G44-10 | `stop` with an unreadable note |
| W11, G44-11 | the top line of the board |

## Results

**Plan review round 1:** 1 Must fix (test callers and `read_running` missing in the caller table), 3 Should fix, 4 FYI. All handled above.
**Plan review round 2:** APPROVE, 0 Must fix. 1 Should fix and 3 FYI (the conditions of step 3, the two red tests, the second full run, the `Launcher` type), handled above.

**Step 2, red on purpose (27 Dec 20:32, laptop).** `pytest tests/ops`: 43 failed, 730 passed. `ruff check .`: all checks passed. Smoke check: passed.
- 37 failures in `test_ops_background.py`: the G44 tests and `test_a_damaged_running_note_means_busy`. The first ones say `assert 'ran' == 'busy'`: the tick woke the chief while claude was still alive, which is the fault of 27 Dec. The others say that `pid_state` does not exist, or that no `claude_pid` was saved.
- 6 failures in the tests under `real_launcher` (4 in `test_ops_chief_tick.py`, 2 in `test_ops_status_board.py`): the code still starts claude with `subprocess.run`, which the safety net refuses.
- Two G44 tests pass already, because they guard what must stay: the runner alone alive is "busy", and an end message next to an unreadable note is recorded first.
- `test_af6` passes before and after: with one process that is gone after the stop, today's code is right too.
- **Not proven yet:** the G44 tests have never been green, because the code of step 3 does not exist. A test that stays red after step 3 can be a mistake in the test. Then Claude chat says which one in the issue, and the builder corrects it in step 4.

**Step 3 (Claude chat, commit 882fb3e).** `pytest tests/ops` on the laptop at the start of step 4: 2 failed, 771 passed. The 2 failures are exactly the two tests of #236. Every G44 test of step 2 is green, and no test of step 2 needed a correction.

**Step 4, tests.** Callers: `queue` in `test_ops_stall.py` and `tick` in `test_ops_fix4_running.py` are test helpers used only in their own file. Each gets a `killer` argument whose default does what it did before, so the other uses need no change. After the change: `pytest tests/ops` 773 passed. `ruff check .`: all checks passed. Smoke check: passed.

**Step 4, one file in `src/` after all.** The GitHub run of ffc51f5 was red on one test: `test_da_g41_set.py::test_the_app_version_is_the_newest_fix_in_claude_md`, `AssertionError: assert 'G44' == 'G42'`. Cause: step 1 put G44 in "Current phase" of `CLAUDE.md`, and that test of G41 then asks for the same number in `src/agents/da_app_version.py`. The plan missed it. `APP_VERSION` is now "G44"; the test files `test_da_g41_set.py` and `test_da_g41_job.py` give 156 passed. This is outside the file list of spec section 7, as `CLAUDE.md` is (choice 4). The only effect in the app: a new AI scorecard run shows "App version G44". Callers: `da_scorecard_job.py:19` and `:156`, `test_da_g41_set.py:215`, `test_da_g41_job.py:87`; they read the constant and need no change.

**Full run 1, 27 to 28 Dec, laptop.** The first three rows ran on the code of ffc51f5 or just before that commit (the same tests and code). The other rows ran on 0d3b03b, which changes only `APP_VERSION` and this plan. One command for `test_da_[g-q]*` hit the time limit and was stopped after about 11% without a failure, so it was split by letter and run again from its start. No file matches `tests/test_[!d]*.py`, and pytest refuses that pattern, so it was left out.

| Batch | Passed | Skipped |
|---|---|---|
| `tests/ops` | 773 | 0 |
| `test_da_a*` | 931 | 1 |
| `test_da_[b-f]*` | 1068, and 2 "xpassed" | 0 |
| `test_da_g1*` | 409 | 0 |
| `test_da_g2*` | 418 | 0 |
| `test_da_g3*` | 965 | 71 |
| the other `test_da_g*` | 1076 | 0 |
| `test_da_[h-q]*` | 398 | 0 |
| `test_da_[r-s]*` | 1109 | 0 |
| `test_da_[t-z]*` and `test_db*` | 741 | 0 |
| **Total** | **7888** | **72** |

0 failed. The GitHub push run 52124196839 on 0d3b03b is green: the whole suite on Linux, with the final `APP_VERSION`. Ruff clean; the smoke check passed on ffc51f5.

**Code review round 1, on b991a7d: PASS, 0 Must fix.** 1 Should fix, 4 FYI.
- Should fix, done: `_write_note` tries again for about a second when Windows refuses to replace the file (`PermissionError`). Claude chat added this in step 3, because the runner and `launch` now both use `running.json`; the spec and this plan did not name it. New test: `test_g44_7_a_note_that_windows_refuses_for_a_moment_is_written_again`. It was never red, because the code was there first.
- FYI, done: the lost space in `NOW =` in `test_ops_chief_tick.py` is back.
- FYI, not built: three rare cases in `ops/chief_tick.py`, now G44-a in `specs/parked-items.md`.
- No round 2: round 1 had 0 Must fix, and after it only one test, one space and texts changed.

**Full run 2, 28 Dec, laptop, on 85f0e1e.** `tests/ops` 774 (just before the commit, the same files); `a*` 931 (1 skipped); `[b-d]*` 723 (and 2 "xpassed"); `[e-f]*` 345; `g1*` 409; `g2*` 418; `g3*` 965 (71 skipped); the other `g*` 1076; `[h-q]*` 398; `[r-s]*` 1109; `[t-z]*` with `test_db*` 741. **Total 7889 passed, 72 skipped, 2 "xpassed", 0 failed**: one more than run 1, the new test of review round 1. Ruff clean, smoke check passed. The GitHub push run 52135944647 on 85f0e1e is green.

**Seen on the laptop during step 4.** `running.json` of this builder holds both pids (2820 and 19692). The builder ran for more than 4 hours with long test batches, and STATUS.md got no "vanished" line. The ticks themselves leave no line when they answer "busy", so Gian or Claude chat still does the check of spec section 7 after the merge.
