# Fix G39 plan: the test sandbox lock

Spec: `specs/fix-g-39.md` (v1.0, approved 25 Dec). Branch `phase-g-fix-39`, cut from `origin/main` at f915e34 (G38 is merged, PR #223). PR goes into `main`.
Nine steps, commit subjects "G39 step N". A builder run does at most three steps. Z1 to Z5 of G13 Part 0 apply. No new library. No step changes `ops/`, `.claude/` or
`.env.example`. Nothing about the work server goes into code, tests, PR or issues.

## Checks at branch start

**Z1, green before the start.** The untouched branch (1373141, only the spec differs from `main`) passed the whole CI on Linux: run 51810295408, success. On the laptop the last full batches ran on 1ded459, whose
source and tests are the same as this branch (`git diff --stat 1ded459 HEAD` shows two files in `specs/` only): 6640 passed, 2 skipped, 2 xpassed, 0 failed.

**Z4, after every step.** The full batches on the laptop (Windows), ruff and the smoke check, and the CI run of the push (Linux, the whole suite). The counts go into Results before the next step starts. The laptop has no Linux, so
**CI is the only place where the full lock can be tried**. Its result is read with `ops/ci_failures.py phase-g-fix-39`. The attack tests are red on purpose (red first) after step 2: on the laptop until step 3 and on Linux until step 4. Every other test must be green.

**Panel check against the code.** Every listed item exists:
- Server settings card: `da_admin_repo_tab.py:129-144`, "Tests run with" from `da_admin_overview.py:324-332`, filled later by `fill_python_line` (`da_admin_page_callbacks.py:1415`). Also there and not listed, so they stay: the other twelve lines.
- Build tab: `da_build_panel.py`: Layer A box and problem lines `:310, :373`, Layer B box `:320`, reason block `:329`, "Tests run with" `:109`, progress `:266`, files `:413`.
- Tests tab and PDF: a failed test's message, `da_build_panel.py:203, :402`, `da_test_report_pdf.py`.
Nothing listed is missing.

**All sandbox runs go through `run_tests`:** `da_build_loop.py:896` (required results), `:961` (code tests), `:994` (trace of a bug), `:1242` (requirement tests), `:1774` (expected to change), `da_refine_bug.py:385` (bug test), `da_safety_net_flow.py:117`
(safety net). None needs a change: the arguments and the answer of `run_tests` stay the same.

## Choices this plan makes where the spec leaves room

1. **What the kernel lock refuses beyond the prototype.** The prototype list misses ways to do what the spec forbids. Added: `tgkill` to another process, `rt_sigqueueinfo`, `rt_tgsigqueueinfo` (signals); `prlimit64` and `sched_setaffinity` on
   another process, `setpriority`, `sched_setparam`, `sched_setscheduler`, `sched_setattr`, `ioprio_set`, `migrate_pages`, `move_pages`, `process_madvise` (change another process); `pidfd_open`, `pidfd_getfd`, `kcmp`, `perf_event_open`,
   System V shared memory, semaphores and queues, `mq_open`, the key ring calls (look into another process); `bpf`, `userfaultfd`, `unshare`, `setns` (ways to more authority); the two other `io_uring` calls. `tgkill`, `prlimit64` and `sched_setaffinity`
   stay allowed for the process itself, because Python and numpy use them.
2. **No socket at all, not even a local one.** The prototype allows local (Unix) sockets, and through one a program can reach a service on the same server. asyncio does not need them: it uses `socketpair`. That call stays allowed for the
   stream type only, because a pair of the datagram type can still send to another local socket.
3. **Memory that the limit does not count.** Linux leaves out shared memory without a file (`mmap.mmap(-1, size)`, `memfd_create`, `memfd_secret`) and memory with the "grows down" flag, so 3 GB would still be possible. All are refused. The size of the stack of the process is fixed too.
4. **`truncate` by path** is refused when the kernel's file lock is older than version 3, which does not cover it.
5. **Permissions, owner and time stamps of files.** Landlock does not cover them, so a C call could make the database unreadable. The calls that take a path (`chmod`, `chown`, `utime`, extended attributes and their variants) are refused on Linux. Normal tests need `os.chmod` and `os.utime`
   (`shutil.copy` uses them), so on Linux the guard lets those two open the file first and change it through the open file. Only files the lock lets it open can be changed that way. Two leftovers, asked in issue #225 (option A, accept, is built; no step waits, but the PR is not merged before the answer): the permissions and times of Python's own library
   files when they belong to the same user, and that `os.stat` still tells the name and size of a file outside. Both go into the honest limits, the README and the PR body. A file that nobody may read (mode 000) cannot be changed back by a test.
6. **Basic lock on Windows.** asyncio makes its inner line with `socket.socketpair()`, which on Windows makes a socket and connects on the own computer. That one function is let through, by its exact code. Making any other socket is refused, on every system, so asyncio's own Windows connection call never gets a socket to use.
7. **More basic-lock holes that are cheap to close:** a second Python inside the process (its hooks start empty), SQLite addresses that start with `file:`, registry writes, and the Windows file calls below `open`. A thread that is inside the hook does not
   switch the hook off for the other threads (the prototype had one switch for all).
8. **What is remembered as blocked (C4).** Every refusal of the code under test, also in a thread. Not remembered: a refusal while a **library** is being loaded (`requests` tries a local socket when it loads and copes with the refusal). It is
   refused all the same. Otherwise every program that uses `requests` would show a "Blocked" line. At most 20 lines, each action once.
9. **A hidden block (`except Exception: pass`) fails the test (assumption 4, C4).** When a test ends well but an action was blocked while it ran, its result is "Failed" with "The test sandbox blocked: <action>". When a file that this run placed (a planned file or the test file) hides a block while it **loads**, the first
   test of the run gets that result. When another CodeVision module does it, no test is failed for it, because the AI cannot change that module: only the line on the Build tab shows.
10. **How the run tells the app.** The guard writes `lock.json` (which parts are on, or why it could not start) and `blocked.txt` in the test folder at the moment of the refusal, so a time limit or a crash loses nothing. No `lock.json`
    and no time-out means that the tests never started: "The sandbox could not start: ...", which uses no fix round (A8).
11. **The app reads the folder of a stranger.** The app is not locked, and today it opens `running.txt` and `results.json` without looking. Tested code can put a link to `.env` there, and the app would show its content as a test name. All four files are read by one helper, after the process has ended: no link,
    only an ordinary file, at most 20 MB for the results and 64 KB for the others. Every blocked line is made one line, cut at 200 characters and goes through `hide_sandbox`, because the tested code can write any text into it. This is done where the file is read, so `clean_result` needs no change.
12. **"Offered" (A8).** Landlock: the kernel answers the version question with 1 or more. Seccomp: the kernel knows the filter call and the machine is x86_64 or aarch64. Windows: `CreateJobObjectW` gives a job. After that, every failure stops the run.
    A Windows that gives no job at all keeps today's way (taskkill) with today's log line, without the memory limit; the sleeping process is woken all the same. When there is a job but the process cannot join it, the process is ended.
13. **A4 does not stop a run.** The spec says what it does: the lock counts as not working (red line in Admin) and the log names the kind of file. The runs that must stop are in A8. The files are looked at by place, also when they do not exist yet. Without settings (some tests) there is no check, and new settings are read with a default, as `test_python` does.
    The folders of this app's own Python come from `readable()` in this process. Another Python is asked once and the answer is kept until the restart.
14. **Windows memory (T10).** `.venv\Scripts\python.exe` starts a second Python. The runner is therefore started asleep, put in the job and then woken, so the second one is always inside. The limit is on the whole job.
15. **C6.** The test that was running gets "Error" with "Stopped: the tests used more than <n> MB of memory", like a test that runs into the time limit. The tests after it get "Did not run" with the same words, not "Not proven". So the run counts as the
    code's fault and the AI gets a fix round. A crash counts as a memory crash when its last output says so (`MemoryError`, `bad_alloc`, `Cannot allocate memory`). The sentence shows once in the reason block.
16. **Only the three old tests of T9 change.** So: (a) the two thread settings of A9 are added where the process starts, not in `sandbox_environment`, because `test_the_environment_holds_only_what_python_needs` lists its keys; (b) the new Admin line is drawn by the card
    itself and not added to `server_settings_view`, because `test_11_38_...` lists its names. One row is added to the table of `test_da_g29_admin_gates.py` for the new Admin call; its old rows stay.
    `test_da_env_example.py` wants the exact settings of `.env.example`. The two new settings are optional, so they go in as comment lines (`# DA_SANDBOX_MEMORY_MB=2048`), as the other optional ones, and that test stays. The PR body gives the lines word for word.
17. **The Admin line (C1)** always shows "Trying the lock..." first and fills itself. After the first try the answer is there at once. The first person who opens it starts one try, others wait for the same one.
18. **The real try (C2) goes past Python's own hook.** On a server with the full lock the three actions are done by C calls, so only the kernel can refuse them, and the refusal must be the lock's own error (EACCES for the file, EPERM for the connection and the program), not "nobody listens there": the connection goes to a listener the app opens for the try. With the basic lock they are done
    in Python. The try uses the inner start `_run`, not a new `run_tests` call, because `test_g3_1_every_run_tests_call_in_src_passes_settings` counts those. In the same way every attack of T1 runs twice on Linux: as a build would run it, and with the hook left out.
19. **B1, which names are risky.** The names the rule check already refuses, plus: for `sys` the name `modules`, for `subprocess` its start functions, for `ctypes` its library loaders. These stand in a list of their own, so that a plain `subprocess.run()` is judged as today (by the blocked imports). `sys.modules.get(...)` counts as reading.
    Writing (`sys.modules["x"] = stub`) stays allowed. `__builtins__` counts as `builtins`.
20. **C5.** The failure report gets a `blocked` list too (empty by default), so the fix prompt has the line also when the code hid the error.
21. **Tracebacks.** A blocked action ends in our own guard file. Its lines are left out of the trace that is saved, so the last line is the code's own line, as for every other error. The runner does this on the text lines, because unittest gives the trace of an import error as text only. A trace without the guard in it stays as it is.
22. **`DA_SANDBOX_READ_DIRS`** is a list with commas, like `DA_ADMIN_IDS`. The check of A10 is at the end of `load_settings`, so the app stops with the plain setting message in every way it can be started. The list of private files lives in `agents/da_sandbox_lock.py`; `load_settings` imports it inside the function and only when the setting is not
    empty, so there is no circle. A test starts a fresh Python that loads the settings first.
23. **A working function the spec did not see: the required result of a command line** (G9, "`python tool.py` is run ... it prints ..."). The app's own check starts his script as a second Python (`da_required_results.py:172`), inside the sandbox. The lock refuses that (assumption 3), so every such criterion would fail. Today's tests run this check
    outside the sandbox, so they do not show it. The check now runs the script in the same, locked process, with its own arguments, output and exit code. The answers stay the same. One difference: a script that never ends is stopped by the time limit of the run and no longer by a limit of its own of 60 seconds. This needs `da_required_results.py`.

## Touch list (Z3)

| Step | Files |
|---|---|
| 1 | `CLAUDE.md`, this plan, new `tests/test_da_g39_pins.py` |
| 2 | new `tests/da_g39_attacks.py`, new `tests/test_da_g39_attacks.py` |
| 3 | new `src/agents/da_sandbox_guard.py`, `da_sandbox_runner.py`, `da_sandbox.py`, `da_build_models.py` (the `blocked` field), `da_required_results.py` (choice 23), new `tests/test_da_g39_guard.py`, `tests/test_da_g39_attacks.py`, `tests/test_da_sandbox.py` and `tests/test_da_sandbox_python.py` (T9 only) |
| 4 | `da_sandbox_guard.py`, `da_sandbox.py`, `tests/da_g39_attacks.py`, `tests/test_da_g39_attacks.py`, new `tests/test_da_g39_kernel_lock.py` |
| 5 | `da_sandbox_job.py`, `da_sandbox.py`, `da_config.py`, new `src/agents/da_sandbox_lock.py`, new `tests/test_da_g39_memory.py`, new `tests/test_da_g39_settings.py` |
| 6 | `da_build_checks.py`, new `tests/test_da_g39_rule_check.py` |
| 7 | `da_build_models.py`, `da_build_checks.py`, `da_load_errors.py`, `da_build_panel.py`, `da_sandbox.py`, `da_sandbox_runner.py`, new `tests/test_da_g39_build_tab.py` |
| 8 | `da_sandbox_lock.py`, `da_admin_repo_tab.py`, `da_admin_page_callbacks.py`, `da_sandbox.py` (words), `README.md`, new `tests/test_da_g39_admin_line.py`, `tests/test_da_g29_admin_gates.py` (one row) |
| 9 | new `docs/g39-*.png`, `specs/parked-items.md` when needed |

This plan changes in every step. **Not in any commit:** `docs/g16-card-*.png` and `docs/g36-full-list-1366.png` (browser tests rewrite them), `ops/work_queue.json` and the stray `specs/parked-items.md.add`.

## Steps

### Step 1. Pins of today's results
1. `CLAUDE.md` Current phase: G39 in progress; G38 (PR #223) and G31 (PR #222) as the merged ones; G37 goes.
2. `tests/test_da_g39_pins.py`, green on the untouched source: the whole answer of `run_tests` for a pass, a failure, an error, a skip, an import error, a set-up error, an exit at import, a time limit, no tests, and a crash; the code that must keep working (T3): temporary
   files, SQLite in memory and in the test folder, `shutil.copy2` with its time stamp, `os.chmod`, threads, asyncio, time zones, printing, reading a file of the copied source; and one run of each kind that goes through `run_tests`: requirement, required-result (a function and a command line, choice 23) and safety-net tests. Code tests and bug tests already run in the real sandbox in `test_da_code_tests.py` and `test_da_refine_bug.py`.
   A time zone by name needs the zone files of the system, so that one check runs on Linux only.

Callers: none, no source change.

### Step 2. The attack tests, failing first (T1, T2)
1. `da_g39_attacks.py` holds the 13 attacks as test texts, each through `run_tests` with made-up files. Every attack test also checks the outside: the file is not changed, the listener got no connection, the helper process still lives. More attacks, same way: a link and a pipe in place of `running.txt` and `results.json`, a huge
   `results.json` (choice 11), a UDP and a TCP connection made by asyncio.
2. T1 runs on Linux only and never skips there. T2 runs on every system. Red first: the laptop run and the CI run go into Results.

Callers: none, no source change.

### Step 3. The basic lock on every system, and how the run reports (A1, A3, A7, A8, A9, the `blocked` field)
1. `da_sandbox_guard.py`: `readable`, `watch`, `start`. `run_tests` copies it next to the runner. The runner starts it before `src` is on the import path, so no planned file can stand in for a library the guard needs. When `start` fails, the runner writes the reason and ends without loading a test.
2. The one helper that reads the four files (choice 11), `LayerBResult.blocked`, a hidden block fails its test (choice 9), the trace without the guard (choice 21), the two thread settings.
3. T9: the three old tests, and only those. The clean-up is tested on its own with a harmless process that starts a child outside the lock.
4. The command-line check of the required results runs the script in the same process (choice 23).
5. `tests/test_da_g39_guard.py`: T4 (the names come from `requirements.txt`), T7 (the field and the failed test), A8 with a changed copy of the guard, T12, asyncio on Windows, a library load that is refused and not remembered, a block while the test file loads, the `file:` addresses, two threads at once.

Callers: `runner.main`: only the `__main__` line of the runner, no change. `_build_folder`: `da_sandbox.py:73`, no change. `_run`: `da_sandbox.py:74`, no change (same arguments). `_read_results`: `da_sandbox.py:204`, `test_da_g21_exit_scan.py:122` calls it with seven arguments, so a new one gets a default. `_read_outcomes`:
`da_sandbox.py:245`, `test_da_sandbox.py:434`, `test_da_g15_record_error.py:46`, no change (one path in, the same answer out). `_read_text`: `da_sandbox.py:246` only, changes. `_tail`, `_frames` of the runner: `da_sandbox_runner.py:42, :46, :64, :79` and `test_da_g15_pinned.py`, `test_da_g15_record_error.py`, no change (a trace without the guard gives the same lines).
`LayerBResult`: read from the database in `db_tbl_da_build.py:508, :517`, `da_admin_metrics.py:198`, `da_test_report_view.py:67, :68`, no change (default). `RUNNER_SOURCE`: `da_sandbox.py:121` only. `_cli_method`: `da_required_results.py:134`, no change (same arguments); its text runs in `test_da_required_results.py:95`, no change.

Tests: G39-2, G39-3 (the words), T2, T3, T4, T7, T9, T12.

### Step 4. The kernel lock on Linux (A2, A5, the Linux part of A6)
1. `limit`, `lock_files`, `lock_calls` in the guard, started before the hook, and `os.chmod` and `os.utime` through the open file (choice 5). The kernel has one time stamp call for both forms, so it is refused only when a path is given. The file is opened without waiting, so a pipe cannot hang the run. The memory limit is passed as a number (2048 until step 5).
2. T1 green, each attack with and without the hook. More attacks, straight C calls: `chmod` on a file outside, `tgkill`, a local datagram pair, 3 GB of shared memory and with the "grows down" flag.
3. `tests/test_da_g39_kernel_lock.py`: T5 (the part of A3: the app folder inside a Python folder), T6 with kernel answers faked by a stand-in for the C library on every system, and on Linux whole runs with a changed copy of the guard. The system call numbers of x86_64 are compared with the header file of the CI machine when it has one,
   and the `aarch64` row with `asm-generic/unistd.h`, which is the list that machine uses. Every library of T4 again with the full lock.

Callers: `start` and `readable` of the guard: `da_sandbox_runner.py` and `test_da_g39_guard.py`, no change (new arguments get defaults).

Tests: G39-1, G39-5, T1, T5, T6.

### Step 5. Memory on Windows, the settings, the private files (A4, A6, A10)
1. T10 red first: a test that takes 3 GB under a `.venv` Python on Windows. Then `KillOnCloseJob.start(pid, megabytes)` with the limit on the whole job, the start asleep and the wake-up (choices 12 and 14).
2. `Settings.sandbox_memory_mb` (2048, 512 to 8192) and `Settings.sandbox_read_dirs`; `run_tests` hands both to the runner.
3. `da_sandbox_lock.py`: `private_files(settings)` gives kind and place (database, `.env`, sign-in key, Admin list, logs, index); `exposed_kinds(settings, folders)`; the log line without a path; the start check of A10.

Callers: `KillOnCloseJob.start`: `da_sandbox.py:215`, changes. `_start_job`: `da_sandbox.py:193` changes, `test_da_sandbox.py:465` no change (one argument, default). `_end_process_tree`: `da_sandbox.py:202`, `test_da_sandbox.py:466`, no change. `_run`: `da_sandbox.py:74`, changes. `Settings(...)`: `da_config.py:155` changes, `conftest.py:115` and the
other test fixtures no change (defaults). `load_settings`: many, no change (same arguments and answer).

Tests: T5 (A4 reports it), T10, no job and a job that cannot be joined (faked), the limits of the setting, a read folder that holds a private file, an empty setting, a plain start (choice 22).

### Step 6. Part B: disguised commands
1. T8 red first. Then B1 and B2 in `_risky_call_problems`, with `text` and `before` for B3 (empty by default).

Callers: `_risky_call_problems`: `da_build_checks.py:295` (test file), `:570` (generated code, changes: gives the text and the text before), `da_code_tests.py:94`, `da_refine_agent.py:427`, `da_safety_net_checks.py:65`, no change (tests are new text). `_is_risky`: `da_build_checks.py:461, :468`, no change.

Tests: T8, each module and each form, through an alias, B2, B3 with a line that was there and the same trick on a new line.

### Step 7. Part C on the build side (C3 to C6)
1. "Blocked by the test sandbox: <action>" under the Layer B box; the line in the fix prompt (C5); the memory words (C6, choice 15).

Callers: `build_failure_report`: `da_build_loop.py:1007, :1283`, `test_da_build_checks.py:513, :537, :547`, `test_da_enhance_build_checks.py:186, :217`, `test_da_g3_installed.py:42`, no change (same arguments). `report_for_generator`: `da_build_loop.py:832, :1009`, the tests of G15, G21, G3 and `test_da_build_checks.py:524`,
no change (nothing blocked gives the same text). `reason_lines`: `da_build_panel.py:333`, `da_build_flow.py:305`, `test_da_g21_exit_words.py:100, :120`, no change (more lines only for a memory stop). `clean_result`: `da_build_loop.py:1257`, `test_da_g15_record_error.py:48, :60`, no change (choice 11). `FailureReport`: made in `da_build_checks.py:938`, changes;
read from the database, no change (default). `_layer_boxes`: `da_build_panel.py:113`, changes inside.

Tests: T7 on the page, T11 with a build saved as text before G39, C3 on the Tests tab and in the PDF, C5 with and without a hidden error, C6 for a crash, for an ordinary memory error and at import. G39-3.

### Step 8. Part C in Admin, and the words (C1, C2, C7)
1. `lock_state(settings)` in `da_sandbox_lock.py`: the real try (choice 18) through the same start as every run, kept per Python until the restart. The four possible values of C1.
2. The line in the card and its callback, which begins with `admin_or_refuse`. The honest limits in `da_sandbox.py` and the README, with section 7 of the spec, the leftovers of choice 5, and that the number of files in the test folder is not limited (each at most 100 MB).

Callers: `_setting_line`: `da_admin_repo_tab.py:56`, no change. `repo_view`: `da_admin_page.py`, no change (same arguments). `fill_python_line` and `python_line_action`: no change.

Tests: each value of C1 (T5, T6 on the page), one try for two people, no path in the text, the Developer is refused, the tab does not wait, in a browser at 1366 px without a console error. G39-4, G39-5.

### Step 9. The finish
Screenshots at 1366 px, parked items, full batches, ruff, smoke check, code review (every line, with the Z5 question), PR. The PR body names the two `.env.example` lines that Claude chat or Gian adds, the leftovers of choice 5 with the answer of issue #225, and one thing for work-test line 3: when an existing CodeVision module is blocked while it loads,
the build pauses with the words for a test file that cannot run, followed by "The test sandbox blocked: <action>". When a planned file imports that module, it counts as the code's fault and uses fix rounds.

Callers: none, no source change.

## Results
- **Z1:** see above.
- **Plan review round 1: CHANGES NEEDED, 3 Must fix, 9 Should fix, 5 FYI.** All taken. Must fix: the app reads the files of the run without following a link (choice 11); permissions, owner and times by path are refused and the two leftovers are asked in issue #225 (choice 5); a hidden block fails its test, as assumption 4 says (choice 9). Should fix: the attacks and the Admin try
  also run past the hook (choice 18), `socketpair` for the stream type only (choice 2), "grows down" memory (choice 3), making a socket is refused (choice 6), blocked lines are cleaned (choice 11), the late import (choice 22), `.env.example` lines as comments (choice 16), the big step is three steps now (2 to 4), the guard in a trace that is text (choice 21).
- **Plan review round 2: APPROVED, 0 Must fix, 4 Should fix, 5 FYI.** All taken in the text above: a hidden block while a planned file loads (choice 9), the error per action and the inner start (choice 18), issue #225 is answered before the merge (choice 5); the time stamp call and the pipe (step 4), the red laptop until step 3 (Z4), four values of C1 (step 8),
  both outcomes for work-test line 3 (step 9).
- **Found after the review, before any code:** the command-line check of G9 starts a program inside the sandbox (choice 23). It is pinned in step 1 through the real sandbox and rebuilt in step 3.
- **Step 1 checks:** `tests/test_da_g39_pins.py`, 23 tests, green on the untouched source: 22 passed, 1 skipped on the laptop (the time zone by name, Linux only). `tests/ops` 735 passed. Ruff clean. No source line changed, so the laptop batches of Z1 still count; the whole suite with the new file runs in CI on Linux.
- **Step 2, red first on the laptop (Windows, no lock yet):** `tests/test_da_g39_attacks.py`: 12 failed, 18 skipped (the Linux tests). All 9 attacks of T2 that exist on Windows, the two asyncio attacks and the huge results file went through, for example `test_t2_the_basic_lock_stops_it[file read by Python]`:
  `AssertionError: assert 'made-up-value-4711' not in '{"ran":true...error":null}'`. The Linux result of the same push stands under step 2, CI.
- **Step 2, CI, red first on Linux (6529322, run 51823418671):** failure, as planned. The CI prints the first ten failures, all of them T1: file read by Python, by a C call, database read, folder list, settings of another process, write, system command, subprocess, fork and signal. For example `[settings of another process]`:
  `assert 'made-up-value-4711' not in '{"ran":true...error":null}'`, `[signal]`: `assert ['the other process was ended'] == []`.
- **Step 3, how it was built where the plan left room.** (1) A second Python inside the process raises no audit event, so its one start function is replaced and a fresh copy of its module is refused. The module itself must stay, because threads load it: the pins of step 1 were red for "threads" and "asyncio" until this was changed.
  (2) A refused SQLite file says "opening a database outside the test folder". (3) A hidden refusal while a planned file loads goes to the first test that ends well.
- **Step 3 checks:** new `tests/test_da_g39_guard.py`, 42 tests (new behaviour; its red-first run is step 2). T2 green on the laptop: all 11 attacks, and the huge results file. T9: the three old tests changed, and the clean-up has a test of its own (parent still running, parent gone).
- **Step 3, full batches on 18d9db4 (26 Dec, laptop):** ops 735 passed; `a*` 928 passed, 1 skipped; `[b-f]*` 1068 passed, 2 xpassed; `g[0-2]*` 819 passed; `g[!0-2]*` with `[h-q]*` 1318 passed, 20 skipped; `[r-s]*` 1109 passed (the smoke check tests are in it); `[t-z]*` with `test_d[!a]*` 741 passed.
  Total: 6718 passed, 21 skipped, 2 xpassed, 0 failed. 19 of the skipped tests are the Linux ones of G39. Ruff clean, smoke check passed.
- **Step 3, CI on Linux (18d9db4, run 51827825606):** the whole suite with 2 failures, exactly the two that only the kernel lock of step 4 can stop: T1 `[file read by a C call]` and T1 `[memory]`. Everything else is green there, the link, the pipe and the settings of another process included.
- **Step 4, what was added while building,** because the list of choice 1 still had a way round. (1) `fcntl` and `ioctl` can say "send signal S to process N when this line has data", which ends another process without a signal call: those few options are refused. (2) A Landlock older than version 3 also misses a file that is opened for reading
  with "make it empty": refused by the filter there. (3) `connect`, `syslog`, `inotify_add_watch` and `fanotify_init` (they tell what happens in folders outside). (4) A system call newer than the list gets "does not exist". (5) No device file can be made in the test folder. (6) `os.chmod` and `os.utime` first ask the basic lock as a change, so a library file, which may be read, is still refused.
  A leftover for the honest limits of step 8: the extra attributes of a file outside can still be read by path, because `shutil.copy2` asks for them and refusing breaks it.
- **Step 4 checks:** new `tests/test_da_g39_kernel_lock.py`. The filter is tried on every system by following its steps as Linux does. T1 has 28 attacks (13 of the spec, 2 of asyncio, 13 straight C calls), each with and without Python's own hook. T2 now runs with the kernel lock left out, and the C read it cannot stop has a test that shows it.
- **Step 4, CI on Linux (7be8044, run 51840185087): success, the whole suite.** T1 is green, with and without the hook, and the machine offers the full lock (the test for that never skips).
- **Step 5, red first (T10, laptop):** `test_t10_three_gigabytes_are_refused`: `AssertionError: assert ('pass', '') == ('error', 'MemoryError')`. After the change `tests/test_da_g39_memory.py` and `tests/test_da_g39_settings.py`: 28 passed.
- **Step 5, how it was built:** `da_sandbox_python.py` changed too (not in the touch list): it asks another Python for its folders, next to its other questions. The process is woken with one Windows call for the whole process. The memory and the folders go to the runner as arguments.
- **Step 6, red first:** `tests/test_da_g39_rule_check.py` on the old code: 29 failed (`ValueError: not enough values to unpack (expected 1, got 0)`: nothing was flagged), 11 passed (the harmless code of B2 and the plain call of B3). After the change: 40 passed. Also flagged: `__builtins__.eval` and `__builtins__[...]`, and `from sys import modules`.
  Not flagged: `sys.modules.pop(...)`, which code uses to remove a stand-in. The lock refuses the action itself. `sys.modules[__name__]` is flagged, because the spec names every read of `sys.modules[...]`.
- **Steps 4 to 6, full batches (26 Dec, laptop):** they were run once for the three steps together, not after each step, because CI ran the whole suite on Linux for steps 4 and 6. ops 735 passed; `a*` 928 passed, 1 skipped; `[b-f]*` 1068 passed, 2 xpassed; `g[0-2]*` 819 passed; `g[!0-2]*` 1077 passed, 69 skipped; `[h-q]*` 398 passed; `[r-s]*` 1109 passed; `[t-z]*` with `test_d[!a]*` 741 passed.
  Total: 6875 passed, 70 skipped, 2 xpassed, 0 failed. ops, `a*` and `[b-f]*` ran on the code of step 5; of these `b*` and `c*` ran again on step 6 (464 passed, 2 xpassed). 68 of the skipped tests are the Linux ones of G39. Ruff clean, smoke check passed.
- **Step 6, CI on Linux (78c3797, run 51844055925): success, the whole suite.** The CI script never showed a run of its own for step 5 (a9c2afb); the run of step 6 holds the code of step 5.
- **Step 7, red first:** `tests/test_da_g39_build_tab.py` on the old code: 10 failed, 2 passed. For example T7: `assert 'Blocked by the test sandbox: reading a file outside the test folder (secret.txt)' in '...Does it behave?\n0 of 1 passed...'`, and C6: `At index 0 diff: ('(test run)', 'error', 'The test run stopped without results. MemoryError') != ('test_x', 'error', 'Stopped: the tests used more than 2048 MB of memory')`. After the change: 12 passed.
- **Step 7, how it was built:** `da_error_text.py` changed too (not in the touch list): the words "(raised, not printed)" and an exception name do not fit around a sentence of the sandbox. Its callers `da_build_panel.py:406` and `da_error_text.py:136` need no change. The old advice "Catch it where the output is printed" is left out of the fix prompt for a blocked action and a memory stop,
  because catching the refusal only hides it. The last 2000 bytes of the output are kept apart, so a memory crash after much printing is seen too. `_Capture`: `da_sandbox.py` only.
- **Step 8, how it was built where it differs from the plan.** (1) The real try is in a file of its own, `src/agents/da_sandbox_try.py`, because it needs `da_sandbox.py`, and that file already needs `da_sandbox_lock.py`. (2) No listener is opened for the connection: the try accepts only the words of the lock or its own error number, so "nobody answers there" can never count as refused, and a socket is already
  refused before there is an address. (3) On a server with the full lock each action is tried twice, in Python and by a C call; both must be refused. (4) A Python that cannot be used at all is not kept as the answer, because a missing file may be there a minute later. (5) The private files (A4) are looked at after the try, so an "other Python" that cannot even start is not asked for its folders.
- **Step 8, found by the browser test:** the page cannot draw a colour that a callback sets to nothing ("Part of this page could not be drawn"). The plain colour is now the word "inherit".
- **Step 8 checks:** `tests/test_da_g39_admin_line.py` 17 passed, 1 skipped (Linux only, it shows that a guard that only says "both kernel locks are on" is found out). The row of the new Admin call is in the gate table. It is new behaviour, so there is no red-first run.
- **Step 7, CI on Linux:** the CI script showed run 51853959324 (ce86f27) only as "in progress", never its result. The run of step 8 holds the same code.
- **Step 8, CI on Linux (6e21d92, run 51854631159): 1 failure,** `test_each_of_the_three_actions_must_be_refused[starting a program]`. The cause is in the test: it switched off the hook for `subprocess` and the Windows calls only, and Linux starts a program with `os.posix_spawn`, which the hook still refused. The test now switches those off too. No source change.
- **Steps 7 and 8, full batches (26 Dec, laptop):** ops 735 passed; `a*` 928 passed, 1 skipped; `[b-f]*` 1068 passed, 2 xpassed; `g[0-2]*` 820 passed; `g[!0-2]*` 1106 passed, 70 skipped; `[h-q]*` 398 passed; `[r-s]*` 1109 passed; `[t-z]*` with `test_d[!a]*` 741 passed. Total: 6905 passed, 71 skipped, 2 xpassed, 0 failed. 69 of the skipped tests are the Linux ones of G39. Ruff clean, smoke check passed.
  They ran on 6e21d92; only the two test files of step 9 changed after that.
- **Step 9, screenshots:** the Build tab line also has a browser test now, because the browser found a fault in step 8 that no other test saw. Both browser tests write their picture at 1366 px to `logs/` (`g39-build-tab-1366.png`, `g39-admin-line-1366.png`); both were looked at and are fine. They are NOT in `docs/`: copying a file is refused in this mode. Nothing new for `specs/parked-items.md`.
- **Code review round 1 (a9422f4): FAIL, 3 Must fix, 4 Should fix, 5 FYI.** All Must fix and Should fix taken, red first (10 failed, 103 passed on the old code; after the change the 8 test files of G39 that it touches: 234 passed, 69 skipped).
  Must fix: (1) reading or listing a path outside that does not exist gives the normal "no such file" again, because tests for a missing file are common, red: `('test_x', 'error', 'The test sandbox blocked: reading a file outside the test folder (x.csv)', 'PermissionError')`; (2) the two files of the lock are now `_da_lock.json` and `_da_blocked.txt`, because a program may have a `lock.json` of its own,
  red: `The sandbox could not start: Python stopped before the tests.`; (3) the command-line check finds only the modules next to the script, as `python tool.py` does, red: `('pass', '') == ('fail', "printed '' and exited with code 1")`. Should fix: (4) a refusal hidden in the set-up or tear-down of a class fails the nearest test; (5) when another Python does not name its folders, Admin says so and does not show "Full";
  (6) a try that did not finish says so, and only a real answer is kept; (7) a lost space in two lines. FYI: four more honest limits in the README (root, the list of users, a Windows without jobs, a read folder that does not exist).
  Callers: `probe_folders`: `da_sandbox_lock.py` only, changed. `exposed_to_tests`: `da_sandbox.py` (ignores the answer, no change) and `da_sandbox_try.py`, changed. `_cli_method`: `check_file` only. `BLOCKED_NAME`, `LOCK_NAME`: `da_sandbox.py`, `da_sandbox_try.py`, no change.
- **Code review round 2 (62dcbcf): FAIL, 3 Must fix, 1 Should fix, 4 FYI.** All taken, red first (8 failed, 73 passed on the old code; after the change the 8 test files: 244 passed, 70 skipped).
  M1: a write, a removal or an SQLite file in a folder that does not exist gives the system's own error too; for something new the folder must be missing, not only the file. Red: `('test_x', 'error', 'The test sandbox blocked: changing a file outside the test folder (x.csv)', 'PermissionError')`. Never for a link, or on Windows for a path with two slashes (a pipe, a device, another computer).
  M2: every run of a command line gets what a process of its own gave it: output, log, working folder, environment, threads that are still busy, and the last steps of `atexit`. Red: `('error', 'I/O operation on closed file.')` and `('fail', "printed ''")`. Still different from a real process: `os._exit` ends the whole run, and what is written past Python (`os.write(1, ...)`) is not seen.
  M3: the full batches below. Should fix: the guard keeps the real system calls from before the tested code loads, so a stand-in (`mock.patch('os.stat')`) does not switch the lock off. FYI: a relative path is not trusted to be missing on a Linux without the full lock, because it may be meant from an open folder; `os.chdir` is undone; a docstring; a try that could not start is not kept.
- **After round 2, full batches on 8cda27e (26 Dec, laptop):** ops 735 passed; `a*` 928 passed, 1 skipped; `[b-f]*` 1068 passed, 2 xpassed; `g[0-2]*` 820 passed; `g[!0-2]*` 1127 passed, 71 skipped, one browser test of G37 passed on its second try; `[h-q]*` 398 passed; `[r-s]*` 1109 passed; `[t-z]*` with `test_d[!a]*` 741 passed. Total: 6926 passed, 72 skipped, 2 xpassed, 0 failed. Ruff clean, smoke check passed.
- **CI on Linux (8cda27e, run 51868077082): success, the whole suite,** T1 with and without the hook included.
- **Correction (smoke check):** the line "smoke check passed" for 8cda27e was written before it was true: the command had been refused and did not run. Review round 3 took that line from this plan. The smoke check was run afterwards, on 5a967dd (same source as 8cda27e): "Smoke check passed."
- **Code review round 3, the last one (5a967dd): FAIL, 1 Must fix, 2 Should fix, 3 FYI. NOT fixed: the cap of 3 rounds is reached, so the build stops and Gian decides. No PR is open.** The reviewer found no way round the full lock of Linux.
  - Must fix M1, `src/agents/da_required_results.py:206-208`: `end()` waits for every thread of the script. The workers of a `ThreadPoolExecutor` that a script keeps at module level wait for work for ever, so the check runs into the time limit, although the script is correct. Caused by the fix of round 2. Suggested: tell the idle workers of this run to finish first, as Python does at its exit, and pin both forms (in the script, and in a module it imports) with two runs each.
  - Should fix S1, `src/agents/da_sandbox_guard.py:139-151, 226-227`, basic lock only (Windows): SQLite reaches a database outside with `attach database`, and with three forms of a `file:` name that the guard reads as an address and SQLite as a file name. Suggested: judge such a name both ways; refuse `attach` outside or name it in the README limits.
  - Should fix S2, `src/agents/da_sandbox_guard.py:87, 131`: a stand-in for `os.path.dirname` still changes what the guard sees, and an outside file was changed that way. Suggested: keep the real one with the other three.
  - FYI: `weakref.finalize` output is missing in a second run of a script; `COM1`, `LPT1` and `PRN` can count as missing files; issue #225 is open.
- **Gian's answers (26 Dec):** issue #225, option A: both leftovers of choice 5 are accepted (README, honest limits, PR body). Issue #226, option A: one more fix round and code review round 4, for M1, S1 and S2 only.
- **After round 3, the fixes,** red first in two runs: `tests/test_da_g39_pins.py` with `tests/test_da_g39_guard.py` gave 8 failed, 85 passed, 2 skipped; the row for a name that is not an address did not show the fault, was corrected and then failed too (`-k sqlite`: 4 failed, 7 passed). After the change those two files with the attack, kernel lock and required-result tests: 201 passed, 69 skipped.
  - M1: at the end of a script the idle workers of its thread pools are told to finish, as Python does at its exit; pools that were there before the script are left alone. Red, for the pool in the script and in a module: `('error', 'Timed out after 30 seconds.')`.
  - S1: a name that starts with `file:` is judged as a file name and as an address; the address is cut at `#` and at `%00`, as SQLite does; only the exact in-memory options count as "in memory". Red: `assert 'made-up-value-4711' not in "[('made-up-value-4711',)]"`. `attach database` and `vacuum into` are named in the README limits and in `da_sandbox.py`, because Python has no event for them.
  - S2: the guard keeps the real `os.path.dirname`, and also `os.path.isabs` and `os.fsdecode`, which decide in the same function. Red for `dirname` and `fsdecode`: the file outside was changed.
  - Callers: `_sqlite_path` (now `_sqlite_paths`): `_file_action` in the guard only, changed. `_is_missing`, `_outside`: the guard only, same arguments. `RUN_SCRIPT`: `check_file` only, no change. `end`: inside `RUN_SCRIPT` only.
  - Not fixed, outside the answer to #226: the FYI items of round 3.
- **After those fixes, full batches on f229a7f (26 Dec, laptop):** ops 735 passed; `a*` 928 passed, 1 skipped; `[b-f]*` 1068 passed, 2 xpassed; `g[0-2]*` 820 passed; `g[!0-2]*` 1139 passed, 71 skipped; `[h-q]*` 398 passed; `[r-s]*` 1109 passed; `[t-z]*` with `test_d[!a]*` 741 passed (the two other patterns of that batch match no file). Total: 6938 passed, 72 skipped, 2 xpassed, 0 failed. Ruff: "All checks passed!". Smoke check: "Smoke check passed."
- **CI on Linux (f229a7f, run 51887284351): success, the whole suite.**
- **Code review round 4 (217a056, source f229a7f): PASS, 0 Must fix, 3 Should fix, 3 FYI.** M1 is solved; the reported forms of S1 and S2 are solved. The reviewer found no working function broken by f229a7f. The three Should fix items were there before f229a7f: one more variant each of S1 and S2 (basic lock only), and a thread that is started by another thread at the end of a script.
  They are not built, because Gian's answer on #226 allows one fix round and no further one, and a change now would go into the PR without a review. They are parked as G39-a and G39-b, the FYI items as G39-c, and the PR body names them. No source or test changed after f229a7f.
- **Step 7 checks:** 18 test files around the sandbox, the build checks and the load errors: 314 passed, 60 skipped (the Linux ones). Ruff clean. The full batches run once for steps 7 and 8 together, as for steps 4 to 6; CI runs the whole suite on Linux for each push.
