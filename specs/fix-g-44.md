# Fix G44: never start a second worker while the first one is still alive

Version 1.0 **APPROVED by Gian, 27 Dec 2026 16:15 SGT**, the (chat) points included (issue #233, option A). Detailed ask, so no
Assumptions questions. Points marked **(chat)** were added by Claude chat after reading the code and the logs.

**Lane: full, small.** Gian asked for the short lane if it fits. It does not: `CLAUDE.md` limits that lane to
screen-only work with no logic, and this changes when the team starts and stops workers. The chief starts the builder
with a normal full-lane prompt.

**Order: start only after Fix G42 is merged. Runs before Fix G43.** Branch `phase-g-fix-44`, cut from the newest
`origin/main` after G42. Builder: commit this spec as `specs/fix-g-44.md` first. Plan with `## Steps`, plan review,
code review (max 3 rounds, results in the plan), ruff, smoke check. Commit subjects "G44 step N". PR into `main` with
`chief_tick.py pr`. **This fix changes the team's machinery: Gian merges it, not the chief.**
Z2, Z3 and Z5 of G13 Part 0 apply. Tests run as in `builder.md`, "Full test run in batches" (twice per fix).

**Protected folders:** `ops/chief_tick.py` and `ops/status_board.py` change. Builders cannot edit `ops/`, so **Claude
chat makes those two edits** (section 6, step 3). The builder writes the tests, the docs and the plan.
**Public repo rule:** made-up data only. **No new library.**

## 0. Goal

One worker at a time, always. A builder in a long test batch is left alone, and nobody works in its folder.

AS400 comparison: the scheduler saw that the submitting job had ended and submitted the job again, without checking
that the job it had submitted was still active. After this fix it looks at both jobs before it submits anything.

## 1. Facts (read 27 Dec: code at 19fb567, plus the logs on the laptop)

### What happened: three "vanished" lines, not two

| Log line | Builder it means | Was it wrong? |
|---|---|---|
| 12:51 | started 12:21 | **Yes, proven.** It committed steps 3, 4 and 5 at 12:53, 13:10 and 13:18, and wrote its own note after 15:19 |
| 13:21 | started 12:51 | **Not known.** It left no note and no reply file, and the test logs do not say which builder ran what |
| 13:51 | started 13:23 | **Yes, proven.** It wrote its own note: it was in a long test batch |

So the 13:21 line is about the 12:51 builder. The line of the 12:21 builder is the one of 12:51.

### The likely cause: the runner was gone, claude was not

- `run_worker` always saves a reply file in `logs/workers/` and writes `worker_done.json` when claude ends. The
  builders of 12:21 and 13:23 both ended by themselves, but the newest builder reply file is from 12:14, no
  `worker_done.json` exists, and no tick logged a result. So their runners were already gone.
- This fits the "runner dead, claude alive" case, and not the "`OpenProcess` was refused" case. The second one is
  still a real gap in the code and is closed too.
- **Not known: what ended the runners.** Before today the ledger has one "vanished" line (14 Nov). The builder of
  13:51 was still "busy" at 15:51.

### Code

- `check_queue` asks only `pid_alive(running["pid"])`. A damaged note reads as `{}` and ends as "vanished".
- `pid_alive` on Windows returns False for every failed `OpenProcess`, and also when `GetExitCodeProcess` fails.
- `real_launcher` uses `subprocess.run`, so the claude pid is never known. It is used **twice**: by `run_worker`
  (background workers) and by `tick --launch` (the chief, in the foreground).
- `start_background` writes `running.json` twice: before the start with `pid: null`, then with the runner's pid.
- `status_board.read_running` also checks only the runner's pid.
- `stop_worker` says "nothing running" when the note is damaged, and leaves the file there.

## 2. What we build

| # | Piece |
|---|---|
| W1 | **Save claude's pid.** `running.json` gets `claude_pid` next to `pid`. `real_launcher` uses `Popen` plus `communicate()` and reports the child's pid through an optional callback. Same command, environment, folder, flags and result as today |
| W2 | **(chat) Only `run_worker` passes that callback.** The chief's own foreground run must never write into `running.json`: at that moment the file belongs to the builder the chief has just started |
| W3 | **(chat) No lost update.** Two processes write the same file. If the note exists with `pid: null`, `run_worker` first waits (up to 30 seconds) until the runner's pid is in it, and only then starts claude and adds `claude_pid`. Pid still missing: do not start claude, write the end message with the reason. No note at all: run as today and save no pid. If saving `claude_pid` fails, stop claude, as `start_background` does today for the runner |
| W4 | **Three answers instead of two.** New `pid_state(pid)`: `alive`, `gone` or `unknown`. On Windows `gone` means: `OpenProcess` fails with error 87 (no such process), or the process has an exit code other than 259. Every other failure is `unknown`. Read the error with `ctypes.WinDLL("kernel32", use_last_error=True)` and `ctypes.get_last_error()`, and declare the handle types. Elsewhere: as today, "no permission" is `alive`. `pid_alive` stays, as "not `gone`", for its other callers |
| W5 | **Vanished only when both are gone.** Inside the time limit, if the runner or claude is `alive` or `unknown`, the tick answers "busy". The 60 seconds of grace for a note without a runner pid stay |
| W6 | **Unreadable `running.json` = "busy".** Unreadable means: the file exists but cannot be opened, is not JSON, or is not an object. Count the ticks in a row in `ops/state/unreadable_note.json` (back to 0 at the first good read). At the **3rd tick in a row** open one `needs-gian` issue, "G44: running.json cannot be read", and stay "busy". A `worker_done.json` that is there is still recorded first, as today |
| W7 | **(chat) A way out of W6.** `chief_tick.py stop` with an unreadable note removes the note and the counter, and says that it could not stop any process because the pid is unknown. The issue text tells Gian to check that no worker runs, then to run it. Without this the team would stay "busy" for ever |
| W8 | **Time limit: stop both.** Past `MAX_WORKER_HOURS`, stop the runner's tree, then claude's tree if claude is not `gone`. This also covers "runner gone, claude alive". `stop_worker` (by hand) does the same |
| W9 | **(chat) Check that the stop worked.** Look again for up to 10 seconds. If one is still not `gone`: keep the note, answer "busy", and open one `needs-gian` issue, "G44: a worker over the time limit could not be stopped". No new worker starts |
| W10 | **Say why.** The Log line becomes `<agent> ended without a result (vanished): runner <pid> gone (<reason>), claude <pid> gone (<reason>)`, for example `no such process` or `exit code 1`. No claude pid: `claude pid not saved`. The words `ended without a result (vanished)` stay exactly as they are, because `chief.md` looks for them. The ledger outcome stays `vanished` |
| W11 | **(chat) The board agrees with the tick.** `status_board.read_running` shows the worker while the runner or claude is not `gone` |

**Windows trap (chat):** the saved runner pid can be the small `python.exe` starter of the `.venv`, not the Python that
runs our code. Never compare it with `os.getpid()`.

**Linux trap (chat):** claude does not lead its own process group there, so `killpg(claude_pid)` finds nothing. Use the
runner's group. The laptop is Windows, but GitHub runs these tests on Linux.

**Keep as is:** the 6-hour limit, the done note, the usage guard, the one-worker rule, `launch` saying "busy" while
`running.json` exists, and the hooks.

## 3. Screens and flows this touches

No Developer Assistant screen. Only the Team status board (issue #30):

| Item | Mark |
|---|---|
| "WORKING: <agent> ... running ..., since ..." line | changes (value only): also shown when only claude is alive |
| Log rows on the board | changes (value only): the vanished line is longer |
| Every other row, bar and link | stays |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not
listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

## 4. Saved data from older versions: what still reads it

- A `running.json` without `claude_pid` (written before this fix): only the runner is checked, as today, and the Log
  line says `claude pid not saved`. It must not crash and must not count as unreadable.
- `worker_done.json`, the ledger and `STATUS.md` keep their format. `unreadable_note.json` is new; missing means 0.
- No database and no setting changes.

## 5. Tests (`tests/ops/test_ops_background.py`, red first)

No real claude and no real process is stopped. The Windows calls are faked, so the tests also run on Linux.

- G44-1 Given the runner is gone and claude is alive, inside the limit, when the tick runs, then it says "busy", the
  note stays, nothing is logged and no second worker starts.
- G44-2 Given both are gone, then the worker is recorded as vanished and the chief wakes, as today, and the Log line
  names both checks and their reasons.
- G44-3 Given Windows `OpenProcess` fails with error 5 (access denied), then the state is `unknown` and the tick says
  "busy". With error 87 it is `gone`. When `GetExitCodeProcess` fails it is `unknown`.
- G44-4 Given an unreadable `running.json`, then ticks 1 and 2 say "busy" with no issue, tick 3 says "busy" and opens
  one issue, tick 4 opens no second one. A good read in between starts the count again.
- G44-5 Given the time limit has passed, then both are stopped and only then the chief wakes. The same with the runner
  gone and claude alive: claude is stopped.
- G44-6 Given a worker that is still there after the stop, then the tick says "busy", keeps the note and opens one
  issue.
- G44-7 Given a background worker starts, then `running.json` holds both pids, whichever process writes first.
- G44-8 Given the chief's own run launches a builder, then the builder's `running.json` never gets the chief's
  claude pid.
- G44-9 Given a note without `claude_pid`, then section 4 holds.
- G44-10 Given an unreadable note, when `stop` runs, then the note and the counter are gone and the text says that no
  process was stopped.
- G44-11 Given the runner is gone and claude is alive, then the board says WORKING.

**Existing tests that change on purpose, and no others:**
- `test_a_damaged_running_note_counts_as_vanished`: now "busy" (W6).
- `test_af6_a_worker_over_the_time_limit_is_stopped_and_the_chief_wakes`: its fake says "alive" even after the stop.
  The fake must say "gone" after it (W9). Its asserts stay.
- The tests that replace `subprocess.run` under `real_launcher` (in `test_ops_chief_tick.py` and
  `test_ops_status_board.py`): only the fake changes to `Popen`. Their asserts stay.

## 6. Steps

1. **Builder:** spec, plan, plan review. Check the facts of section 1 against `ops/state/worker_note.md` and the logs,
   and write in the plan anything new about what ended the runners. An unknown cause does not stop this fix.
2. **Builder:** the tests of section 5, pushed red. A red GitHub run is expected here: the chief starts no builder for
   it. No PR yet. Then open a `needs-gian` issue, "G44: Claude chat must now edit ops/ (step 3)", and end the run.
3. **Claude chat:** W1 to W11 in `ops/chief_tick.py` and `ops/status_board.py`, tried in the cloud with Python 3.14
   against the branch's tests, then put on the laptop **while no worker runs**, because the next tick already uses it.
   Then the chief commits those two files ALONE, subject "G44 step 3: one worker at a time (ops)".
4. **Builder:** `docs/automation.md` (what "vanished" means now, the unreadable note, `stop`), full checks, code
   review, PR. A review finding in `ops/` goes to Claude chat through a `needs-gian` issue, not into a workaround.

## 7. Acceptance

- G44-1 to G44-11 pass on the laptop and on GitHub. `git diff --stat origin/main` shows only the two `ops/` files,
  `tests/ops/`, `docs/automation.md` and `specs/`.
- Full tests green, ruff clean, smoke check passes.
- After the merge, on the laptop: during the next builder run `running.json` holds both pids, and a tick during a long
  test batch leaves the builder alone.

## 8. Not in this fix

- What ended the runners. If W10 shows it again, that is a new fix with better evidence.
- A pid that Windows gives to another program after the worker ended. That risk exists today. It would show as "busy"
  until the time limit.
- The chief started a builder a third time at 13:51. `chief.md` says to ask Gian at the second "vanished" of a stage.
  A rule to enforce that in code would be its own fix.

## Work-test lines for Gian

None. Nothing changes in the app.
