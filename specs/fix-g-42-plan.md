# Fix G42 plan: AI scorecard, the full check (Part E)

Spec: `specs/fix-g-41.md` (v1.0, approved 25 Dec), Part E, tests T11 and T12, criteria G42-1 and G42-2. Branch `phase-g-fix-42`, cut from `origin/main` at 19fb567 (the merge of G41, PR #230). PR goes into `main`.
Five steps, commit subjects "G42 step N". A builder run does at most three steps. Z1 to Z5 of G13 Part 0 apply, with the test rhythm of 26 Dec (full batches twice per fix). No new library, no table, no rulebook field, no `.env` setting. No step changes `ops/` or `.claude/`. Made-up programs, documents and data only.

**Gian checks the samples (E4 and the note in the queue).** Step 1 opens one `needs-gian` issue with all samples and expected results in readable form. The other steps go on. **The PR is opened only after Gian has said yes on that issue**, because the chief merges a green PR by itself. Until then the worker note says: do not open or merge the PR before a yes on that issue.

## Checks at branch start

**Z1, green before the start.** The last merged PR is #230 (`phase-g-fix-41`). Its last GitHub runs, on 04528d9, are green: pull_request run 52016070024 and push run 52016058432, the whole suite on Linux. No baseline batches on the laptop are needed.

**Panel check against the code.** The spec's list says for the tab "AI scorecard": everything on it is new. G41 built it in `da_admin_scorecard_tab.py:78` (`scorecard_shell`: Latest result, The 20 requests, The tries of one request, Earlier runs). G42 adds to this tab only: a second button, one card for the 6 programs, and one column in the list of runs. Changes: the title of the shared question box, which names the check that was asked for, and the verdict line of a full check, which also says "Built and correct: 5 of 6" beside the score. Stays: "Run the quick check" and its question, Stop, the progress bar, the two choice boxes (Run, Compare with), Download as PDF (it gets one more table), the table of 20, the tries, and the form for a result by hand. Every other tab, Overview included, stays.

**Old tests that change, and the spec line for each.** Nothing else in an old test is edited. A test that is only added to is named in its step.
| Test | Why |
|---|---|
| `test_da_g41_tab.py:118, :120` (the stand-in for `start_scorecard` takes two arguments) | E1: the start also says which check, so the stand-in takes a third argument |
| `test_da_sandbox_python.py:100` (counts the calls of `run_tests` in `src/`: 7) | E3: our own checks run in the G39 sandbox, which is the 8th call, and it passes `settings`. Found in step 3 by the GitHub run of step 2; the plan had missed it. Only the number changes |

## Choices this plan makes where the spec leaves room

1. **The 6 builds have their own conversation.** The quick check stays exactly as it is: 60 tries, test set 1. After it, each of the 6 requests is asked once more, now with its fixed file name, function name, input and output (E2) in the last box of the form, and goes on to the Tester. The other way was to put these facts in the 20 requests and to continue the third try. Then the quick check would get other texts, the set number would have to go up, and the scores of G41 could no longer be compared. The cost is 6 more conversations in a full check.
2. **Score and size.** The score out of 60 of a full check comes from the same 60 tries, so it is compared with the last complete run of either kind (C4). The 6 are a second number, "Built and correct: 5 of 6", never added (E6).
3. **Verdict (E6).** "Worse" also when 2 or more fewer of the 6 pass than in the last complete full check with the same test set and the same checks number (choice 8). So a verdict can have two earlier runs: one for the 60 and one for the 6. `Verdict` gets a second field for it (`earlier_full`), and the sentence names both dates when they differ. When a run is chosen in "Compare with", only that run counts: a chosen quick check compares the 60 only, a chosen full check compares both. Without an earlier full check the 6 are shown and not compared. More programs that pass never make a verdict "Better": the spec does not say so.
4. **Where our own cases live (E3).** In one data file, `src/data/da_scorecard_checks.json`: for each of the 6 the file, the function, and the cases (name, negative or not, input, expected). A JSON file and not Python, because the index job reads `*.py` files only (`da_code_splitter.py:56`), so the cases can never come into an index, a search hit or a prompt. They are also not in the sample code folder, which the run uses as its index and as the source of the sandbox. The code that runs the cases is `src/agents/da_scorecard_harness.py`. It holds no case and no expected result.
5. **How a case runs.** A small plain program makes one test file: the text of the harness, the cases of this request, and one test method for each case. `da_sandbox.run_tests` (the G39 sandbox, unchanged) runs it after the build on the files in the pretend folder. The result of each case is saved with its name and a short message.
6. **Fair comparison.** The harness compares meaning where the layout does not matter: JSON as data, markdown without empty lines, spaces at the end of a line and the number of dashes in a table line. The words, their order and the numbers must be exact, and the contract in the request says each of them. An error is an answer that starts with "ERROR:" (or has the key error in the JSON), so its wording is free.
7. **What the 6 get as stand-ins (E2).** Number 4 gets a real small Word file, made by the harness with the standard library. Number 6 gets a search function that returns fixed pieces. Number 7 gets three tools and an AI function with a fixed answer. The harness writes down which of them were called.
8. **The checks file has a number**, starting at 1, saved with each full check. When a case changes, the number goes up and the 6 are not compared with older runs.
9. **How each ending counts.** Three failed AI calls in a row end the run (B6), also between the builds.

   | Ending | Our checks run | Result |
   |---|---|---|
   | The request was not agreed, or Approach did not finish because the AI gave no usable plan or test plan | no | Not passed, with the reason |
   | `run_build` gives `done`: any label, "Not passing" and "Unable to assess" with code included | yes | Passed when all our checks pass |
   | `unable` (no usable function names or tests came from the AI, before or after there was code) | no, nothing was written | Not passed, label "Unable to assess", with the loop's own reason |
   | `interrupted` because a call to the AI failed, the sandbox did not start, or the app had an unexpected error | no | App error, the run goes on |
   | `interrupted` for another reason (a package that is refused twice, a reply that was cut off or a change that is too big, tests that never reported) | no, nothing was written | Not passed, with the loop's own reason, because another model may do better |
   | Our own checks could not run (the sandbox did not start) | tried | App error |
   | Stop was pressed (`cancelled`) | no | Nothing is saved for this program, the run ends as Stopped |
10. **The pretend developer in Approach** presses the first option of a design choice, as the smoke check does, accepts the plan, and gives a fixed reason when the plan has too many files. A failed first plan or test plan is tried again once. In number 10 he accepts the safety net as it is.
11. **"The Tester said ready"** means that the build ended READY_FOR_REVIEW, with the label "Ready for your review" or "Ready with warnings". When one of our checks then fails, the result gets the red mark of E5. When our checks could not run (the sandbox did not start) it is an App error and no red mark.
12. **Slots (E7).** A scorecard build takes one of the `build_max_parallel` slots (the number of the live rulebook). It is never in the queue: it starts only when no developer's build waits and a slot is free, so a developer who comes later still goes first. The safety net of number 10 follows the same rule. A build that already runs is not stopped for a developer; with a limit of 1 he waits until it ends. That is an honest limit. While it waits for a slot the job shows the pause line of today, writes a sign of life at each look (otherwise its lock counts as dead after 30 minutes), reads Stop, and leaves the wait out of the minutes of the build.
13. **Same request number, two databases.** The temporary database of a try starts at request number 0001, and a developer can have a request with that number. The builds list and the "one safety net at a time" list of the server are kept by request number, so a scorecard run uses a key of its own there. Without this a developer could see "The safety net is already being written" for his own request.
14. **Stop** works also during a build: before each AI task of the build the app looks at Stop. (A second question inside one task, after an unusable reply, does not look.) The build loop turns an unknown error into `interrupted`, so the app ends the build by the loop's own way for a cancelled build, and looks at Stop once more after it. The program that was cut off is not saved.
15. **Progress.** First "12 of 60 done ..." as today, then "2 of 6 programs built. Now: number 5, ...". The time left is shown for the 60 only, because 6 is too few to measure a speed; the line then says "then 6 programs to build". The bar starts again at 0 for the 6.
16. **By hand (D6)** stays for the 60 tries. The 6 are judged by fixed cases, so there is nothing to look at by hand.
17. **Roles.** A build also uses the Tester model, and a full check saves its name too (C5). Overview compares only roles that both have, as built in G41.

## Data shapes

- `da_scorecard_requests.json`: the 6 requests get one more key, `contract` (short lines, each at most 300 characters, so a line fits in one item of the requirement). The set number stays 1, because the quick check does not use it.
- `da_scorecard_checks.json`: `checks_number`, `programs` (6), each with `number`, `file`, `function`, `cases` (`name`, `negative`, `input`, `expected`).
- `ScorecardRun` gets `to_build` (the numbers, empty for a quick check), `checks_number` and `builds`. All have a default, so a file from G41 still opens. A complete full check must have all its builds.
- `BuildResult`: number, passed, reason, error, label, ready, checks (name, negative, passed, message), rounds, seconds, calls, cut, unusable, tokens, questions with answers, requirement.

## Touch list (Z3)

| Step | Files |
|---|---|
| 1 | `CLAUDE.md`, this plan, new `specs/fix-g-42-samples.md` (the page Gian reads, made from the data files by `tests/da_scorecard_programs.py`), `src/agents/da_app_version.py`, `src/data/da_scorecard_requests.json`, new `src/data/da_scorecard_checks.json`, `src/pydantic_classes/da_scorecard_models.py`, new `src/agents/da_scorecard_harness.py`, new `src/agents/da_scorecard_checks.py`, new `tests/da_scorecard_programs.py` (right and wrong sample programs), new `tests/test_da_g42_checks.py` |
| 2 | new `src/agents/da_scorecard_build.py`, `da_scorecard_try.py`, `da_build_runner.py`, `da_safety_net_flow.py`, `da_scorecard_models.py`, `tests/da_scorecard_ai.py`, new `tests/test_da_g42_build.py`, new `tests/test_da_g42_slots.py` |
| 3 | `da_scorecard_models.py`, `da_scorecard_scores.py`, `da_scorecard_job.py`, `da_admin_job.py`, new `tests/test_da_g42_run.py`, `tests/test_da_g41_apart.py` (one more case) |
| 4 | `da_admin_scorecard_tab.py`, `da_admin_scorecard_callbacks.py`, `da_scorecard_pdf.py`, new `tests/test_da_g42_tab.py`, `tests/test_da_g41_tab.py` (table above) |
| 5 | new `tests/test_da_g42_browser.py`, `README.md`, `specs/parked-items.md` when needed |

This plan changes in every step. **Not in any commit:** `docs/*.png` that older browser tests rewrite, `ops/work_queue.json` and the stray `specs/parked-items.md.add`.

## Steps

### Step 1. The 6 contracts, the cases with their expected results, and Gian's issue (E2, E3, E4, T11)
1. `CLAUDE.md` Current phase: G42 in progress; G41 (PR #230) and G40 (PR #229) merged; G39 goes. `APP_VERSION` becomes "G42".
2. The contracts of 1, 4, 5, 6, 7 and 10, the checks file (at least 5 cases each, of which at least 2 are negative), the harness (plain Python without 3.14-only syntax, because the sandbox can use CodeVision's own Python) and `da_scorecard_checks.py`: `load_checks`, `check_file(program)` and `run_checks(settings, policy, program, code)`.
3. For each of the 6, one correct sample program and at least two wrong ones, in `tests/`. They prove the cases before Gian reads them.
4. The `needs-gian` issue: for each of the 6 the contract, each input and each expected result in plain form, the COBOL sample first. It also names choice 1, so that Gian knows the 6 are asked in a conversation of their own. This item is then `WAITING #N`.

Callers:
- `APP_VERSION`: `da_scorecard_job.py:18, :148`, `test_da_g41_set.py:215`, `test_da_g41_job.py:87`, no change: they read the constant.
- `ScorecardRequest`: `da_scorecard_person.py`, `da_scorecard_try.py`, `da_scorecard_set.py:20`, `test_da_g41_set.py:209`, no change: the new key has a default.
- `run_tests`: called, not changed.

**What "no text of our checks" means (T12).** A contract must name fixed words such as None, Not scheduled and ERROR:, and these are also in expected results. So each request has made-up names of its own in its cases (its secret words, for example a program name). The test looks for all secret words, and for all whole inputs and whole expected results of 8 characters or more that are not a contract word.

Tests: T11 in the real sandbox; 5 or more cases with 2 negative for each; every contract line is accepted as a message of a developer, is at most 300 characters and has nothing for the word check, and the joined lines fit in the last box (4,000 characters); the contract names the file and the function; none of the texts above is in the requests file; the file is not Python and not ignored by git; a program that is missing, does not load, never ends, or prints; an old request file without `contract`.

### Step 2. The runner up to the pretend folder (E1, E7)
Two commits: first the slots and keys (item 3), then the runner (items 1 and 2).

1. `da_scorecard_try.py`: the part of `_run` up to the agreed requirement becomes a function that the build uses too (`agree`). `settings_for` gets the sample code as sandbox source for a build only. The frame of `run_try` (temporary database, errors, counts) is shared.
2. `da_scorecard_build.py`: `run_build_try` (it does the waiting for a slot, with the Stop it was given and the sign of life of the space, so `da_scorecard_space.py` does not change): agree, Discover, the safety net for number 10, Approach, the folder check and the write with `FakeBrowserFolder`, the build with `da_build_loop.run_build` in the scorecard's thread, then `run_checks`, then the `BuildResult`.
3. `da_build_runner.scorecard_slot` and the scorecard's own keys (choices 12 and 13).

Callers:
- `_run`, `settings_for`: `da_scorecard_try.py:121, :124`, `test_da_g41_try.py:139`. `settings_for(settings, db_path)` keeps its two arguments and its answer.
- `run_try`: `da_scorecard_job.py:197`, `test_da_g41_try.py:45`, `test_da_g41_job.py:62-68` and `test_da_g41_browser.py:36, :41, :43` (stand-ins that take exactly these 6 arguments), no change: the call at `da_scorecard_job.py:197` keeps its form.
- `safety_net_slot`: `da_safety_net_flow.py:101`; `_one_at_a_time`: `da_safety_net_flow.py:149, :421`; `is_safety_net_running`: `da_safety_net_flow.py:466`. No change for a developer: another key and another wait only while a scorecard space is set.
- `active_count`, `anything_going`: `da_scorecard_job.py:211`, `test_da_build_runner.py`, `test_da_g41_job.py:292`, no change. A scorecard build counts as active, and it asks only between two of its own items.
- `run_build(..., client_factory)`: called with its existing argument. The factory looks at Stop first.

Tests: a scripted good AI builds each of the 6 and passes all our checks; a build that the Tester calls ready with wrong code (G42-2); a build that ends Not passing with our checks still run; a request that is not agreed; a plan with another file; a failed plan; an AI that cannot be reached during a build; Stop during a build; each ending of choice 9; **T12**: every prompt of all 6 builds is collected and none holds one of the texts named in step 1; slots: a developer who comes later goes first, the limit holds, Stop while it waits, a wait longer than 30 minutes with a made-up clock keeps giving a sign of life; a developer with the same request number can write his safety net; nothing is written outside the temporary folder.

### Step 3. The run, the score of the 6 and the verdict (E1, E5, E6)
1. The models, `start_scorecard(settings, who, wait, full)`, the builds after the 60 tries with the pause for developers before each one, save after each one, and the progress line (choice 15).
2. `da_scorecard_scores.py`: `built(run)`, `false_ready(run)`, and the extra rule in `compare` and `verdict` (choice 3).

Callers:
- `start_scorecard`: `da_admin_scorecard_callbacks.py:109`, `test_da_g41_job.py:73, :102, :106, :162, :219, :251, :317, :333`, `test_da_g41_apart.py:69`, no change: `full` is off by default. The callback changes in step 4.
- `compare`: `da_admin_scorecard_callbacks.py:47`, `da_scorecard_scores.py:96`, `test_da_g41_scores.py`; `verdict`: `da_admin_scorecard_callbacks.py:48`, `test_da_g41_scores.py`, `test_da_g41_store.py:88, :91`, no change for two quick checks.
- `_scorecard_line`: `da_admin_job.py:245`; `ScorecardRun.size` stays 60: `da_scorecard_job.py:226`, the tab and the PDF, no change.
- `ScorecardRun(...)`: `da_scorecard_job.py:146` (gets the new values), `test_da_g41_scores.py:38` (`make_run`), no change there: the new keys have a default. Read by `da_scorecard_store.py:115`, no change.
- `newest_complete`: `da_admin_overview.py:135`, no change: a full check is a complete run too.

Tests: a whole full check with the scripted AI (60 of 60, 6 of 6); fewer by 1 and by 2; full after quick and quick after full; another checks number; the red mark never hides in "About the same"; a file from G41 opens; Stop, a pause, three connection errors and a restart during the builds; one app error in a build; the byte-for-byte test of G41 with a full check.

### Step 4. The tab and the PDF (E1, E5, E6)
1. The button "Run the full check" with the same question ("This sends about ..."), with the numbers of the last full check. The card "The 6 programs": number, request, our checks passed, the label of the build, fix rounds, minutes, tokens, result, and the result in the last full check. The red mark: "The Tester said ready, but our checks failed". Under each program its cases, the questions and the requirement. The list of runs gets the column "Built". The PDF gets the same table.

**One box, two buttons.** A small store on the page (`dcc.Store`) remembers which button opened the box. The title follows it ("Run the quick check?" or "Run the full check?"), and Start sends it on.

**The numbers in the question (D2).** Each button uses the last complete run of its own kind. No quick check yet but a full one: the calls and the minutes of its 60 tries only. No full check yet: the calls of the last quick check (or its estimate of 300) plus an estimate of 40 calls for each of the 6, and "It is not known yet how long."

**Beside the score (E6).** `verdict_line` shows "Built and correct: 5 of 6" next to "57 of 60" for a full check, at the top and above the table. The PDF says the same under its score line (`da_scorecard_pdf.py:31`).

Callers:
- `scorecard_shell` (gets the button, the store and the card): `da_admin_page.py:332`, `test_da_g41_tab.py:248`, `test_da_g41_overview_pdf.py:138`, no change: it has no arguments. `_start_box` (its title): `da_admin_scorecard_tab.py:87`, no change in the call.
- `verdict_line`: `da_admin_scorecard_tab.py:182, :252`, no change: same arguments.
- `ask_to_start`: `da_admin_scorecard_callbacks.py:206`, `test_da_g41_tab.py:77, :103, :112`, `test_da_g29_admin_gates.py:102`; `start_run`: `da_admin_scorecard_callbacks.py:207`, `test_da_g41_tab.py:78, :119, :121`, `test_da_g29_admin_gates.py:103`. Only the two calls in the callbacks change; `full` is off by default.
- `draw_scorecard`: `da_admin_scorecard_callbacks.py:186` (gets the new outputs), `test_da_g29_admin_gates.py:101`, `test_da_g41_tab.py:50, :62`, `test_da_g41_overview_pdf.py:133, :137`, no change in the tests: same arguments, more outputs.
- `scorecard_pdf`: `da_admin_scorecard_callbacks.py:150`; `facts`: `da_admin_scorecard_callbacks.py:150`, `da_admin_scorecard_tab.py:182`; `top_content`: `da_admin_scorecard_callbacks.py:71`; `runs_content`: `da_admin_scorecard_callbacks.py:79` (one more column); `start_text`: `da_admin_scorecard_callbacks.py:100, :102`. No change in arguments.

Tests: both buttons off with the fake AI and while a run goes; the question for both, with and without an earlier run of each kind; Start runs the check whose button opened the box; the card with and without a full check; the red mark; a refusal for a Developer; the label scan; the PDF.

### Step 5. The finish
Browser test at 1366 and 1920 wide with pictures, README (what the full check does, and the honest limits; one of them: only 20 runs are kept, so 20 quick checks in a row remove the last full check), full batches, ruff, smoke check, the G12 safety net, code review (max 3 rounds, with the Z5 question), and the PR after Gian's yes on the samples. The PR body names that issue, and choices 1, 3, 6, 10, 12 and 13 and the work-test line.

Callers: none, no source change.

## Results
- **Gian's answer on #231, 27 Dec: option A.** The plan is approved as it is and step 1 may start.
- **Step 1, done 27 Dec.** The 6 contracts, the checks file (7, 7, 7, 6, 7 and 6 cases; 2, 3, 3, 3, 4 and 2 of them negative), the harness and `run_checks`. The 6 right programs pass every case in the real sandbox. Each of the 24 wrong programs (4 for each request) and the sample program with the known fault of number 10 fails. Tests: `test_da_g42_checks.py` with the G41 tests of the set, job, try, person, scores and store: 333 pass. Ruff clean, smoke check passed.
- **WAITING #232:** Gian checks the samples and expected results. Only the PR waits for it. A comment of a worker on such an issue is read as Gian's own answer (`ops/answers.py:87`), because both use the same account. So never comment on #232: change its text with `gh issue edit`. (On 27 Dec a comment that corrected a link stood there for a few minutes. It is deleted, and `chief_tick.py answer 232` says "no answer yet".)
- **The samples page.** The body of an issue goes through a command that may not hold the signs of XML and of a markdown table. So all inputs and expected results are on one page, `specs/fix-g-42-samples.md`, and the issue names every case in words and links to that page. A test compares the page with the data files.
- **Step 2, done 27 Dec, in two commits.** First the slot and the key (`take_scorecard_slot` and `free_scorecard_slot` in `da_build_runner.py`, `_one_at_a_time` in `da_safety_net_flow.py`), then the runner `da_scorecard_build.py`. In `da_scorecard_try.py` the frame of a try is now `in_own_database` and the talk is `agree`; `run_try` and `settings_for` keep their arguments and answers. All 6 programs are built by the scripted AI, pass our cases, and T12 holds for every prompt. Tests: `test_da_g42_build.py`, `test_da_g42_slots.py`, the G41 tests of the try, job, apart and person, and `test_da_safety_net_flow.py`: 136 pass, and 2 more tests for the safety net were added after that run.
- **Four details of step 2 that the plan did not say.** (1) The safety net of number 10 follows the table of choice 9: no usable net is "Not passed", no answer from the AI or no sandbox is an App error. (2) `take_scorecard_slot` gives yes or no, and the waiting is in `da_scorecard_build.py`, because only that file knows Stop. (3) `run_build_try` takes `waiting(True or False)`: step 3 must pass a function that writes the pause line with it, `_beat(folder, run, paused=...)`. (4) The time spent waiting for a slot is taken off the seconds of the build.
- **For step 3.** `run_build_try(space, settings, rulebook, item, stop, waiting)` gives a `BuildResult` or raises `RunStopped`. `BuildResult.false_ready` is the red mark. `ScriptedBuilder` in `tests/da_scorecard_ai.py` can do a whole full check, because it remembers the last request it saw. The byte-for-byte test of G41 with a full check (step 3) also proves that a build writes nothing outside its temporary folder; step 2 tests only the real database.
- **GitHub run of step 2 (3b2196c) was red** on one test, `test_da_sandbox_python.py::test_g3_1_every_run_tests_call_in_src_passes_settings` (8 calls and not 7). Cause: step 1 added a call of `run_tests` and the plan did not list this test. It passes `settings`, so only the number in the test changes. Same failure seen on the laptop, then fixed.
- **Step 3, done 27 Dec.** `start_scorecard(..., full=True)` runs the 60 tries and then the 6 builds in the same loop (`_work_list`), saved after each one. `ScorecardRun` has `to_build`, `checks_number` and `builds`; `built`, `false_ready` and the second rule are in `da_scorecard_scores.py`. A whole scripted full check gives 60 of 60 and 6 of 6, and the byte-for-byte test of G41 passes with a full check. Tests: `test_da_g42_run.py`, `test_da_g42_checks.py`, the G41 tests of the scores, store, job, apart, tab, overview and PDF, `test_da_admin_job.py`, `test_da_sandbox_python.py`: all pass. Ruff clean, smoke check passed.
- **Three details of step 3 that the plan did not say.** (1) The sentence of a verdict always starts with the red mark ("Number 10: the Tester said ready, but our checks failed."), also for a first run, so it is never hidden behind "About the same". The word of the verdict does not change by it, because E6 does not say so. (2) When the only earlier full check used another number of our own cases, the sentence says that the programs are not compared. (3) `Verdict.why` holds no dates: the tab adds "Compared with <date>" today. So the second date, of `earlier_full`, is step 4 (the tab and the PDF).
- **Step 4, done 27 Dec.** The tab has "Run the full check", one question box for both buttons (`da-score-kind` remembers which one), the card "The 6 programs" and the column "Built" in the list of runs. The PDF has the same table and the reasons. The words of one program row (`build_row`, `BUILD_COLUMNS`) and of the comparison (`compared_with`, with the second date of choice 3) are in `da_scorecard_scores.py`, so the tab and the PDF use the same ones. Tests: `test_da_g42_tab.py` (with one browser test of the box), the G41 tests of the tab, Overview, PDF, scores, store and browser, the Admin gates, the label scan and the Admin page: all pass. Ruff clean, smoke check passed.
- **Four details of step 4 that the plan did not say.** (1) "Fix rounds" is the rounds minus the first one, as on Admin Overview, because the first round writes the program. (2) The card follows the box "Run", as the table of 20 does. For a quick check it says so, and how to see the programs of a full check. (3) The choice boxes name the count too ("60 of 60, built 5 of 6"), so a full check can be found there. (4) The badge of the verdict is also red when the Tester said ready and our checks failed; its word does not change.
- **Gian's answer on #232, 27 Dec: option A.** All 6 sample programs and expected results are right. The PR no longer waits for him.
- **Step 5, done 27 Dec.** The browser test at 1366 and 1920 wide and the README. The GitHub run of 1b2679b was red: no test failed, and `ruff` on the laptop refused one line of the browser test that was too long. The line is wrapped in f16865f (words only, no code), and the GitHub run of f16865f is green (push run 52072239781, the whole suite on Linux).
- **Full run 1, 27 Dec, on the code of f16865f** (the first two rows ran just before that commit, which changes only a docstring). Two batches hit the 30 minutes limit of one command, so they are split by letter.
  | Batch | Passed | Skipped | Note |
  |---|---|---|---|
  | `tests/ops` | 735 | 0 | |
  | `test_da_a*` | 931 | 1 | |
  | `test_da_[b-d]*` | 723 | 0 | and 2 "xpassed". The command was stopped by the time limit after these files, so pytest printed no summary: counted from its progress lines, no failure |
  | `test_da_[e-f]*` | 345 | 0 | |
  | `test_da_g1` to `g38` | 1497 | 1 | also stopped by the time limit after these files: counted from the progress lines, no failure |
  | `test_da_g39*` | 295 | 70 | |
  | `test_da_g40*`, `g4_*`, `g5` to `g9`, `g_*`, `gi*` to `gu*` | 610 | 0 | |
  | `test_da_g41*` | 322 | 0 | |
  | `test_da_g42*` | 143 | 0 | |
  | `test_da_[h-q]*` | 398 | 0 | |
  | `test_da_[r-s]*` | 1109 | 0 | |
  | `test_da_[t-z]*` | 621 | 0 | |
  | `test_db*` | 120 | 0 | |
  | **Total** | **7849** | **72** | and 2 "xpassed", 0 failed |

  Ruff clean, smoke check passed.
- **Code review round 1, 27 Dec: FAIL, 1 Must fix, 1 Should fix, 3 FYI.**
  - Must fix: the red mark also showed when the Tester's review could not be used ("Unable to assess"), because `ready` looked at the status of the request, which is then the same as for a ready build. Now only the labels "Ready for your review" and "Ready with warnings" count as ready (choice 11). `da_scorecard_build.py`, in `_build`. Callers of `ready`: only `BuildResult.false_ready` in `da_scorecard_models.py`, no change.
  - Red first, the new test before the fix: `test_a_tester_review_that_is_not_usable_is_checked_and_gives_no_red_mark`, `AssertionError: assert (not True) where True = BuildResult(number=5, passed=False, reason='1 of our 7 checks failed: A job that waits for two jobs.' ...).ready`, 1 failed. After the fix it passes.
  - Should fix: the same test proves that our checks run for "Unable to assess" with code (choice 9).
  - FYI, taken: a lost space in `da_admin_scorecard_tab.py`, and the README says that an App error counts as not correct. FYI, not taken: a public name for `loop._Cancelled`, because it changes the build loop; the Stop tests notice a new name.
  - Tests after the fixes: `test_da_g42_build.py`, `_run`, `_slots`, `_tab`, `test_da_g41_tab.py` and `test_da_g41_overview_pdf.py`: 106 pass. Ruff clean, smoke check passed. Run 1 (f16865f) is the last full run on the laptop. The GitHub run of these fixes was still going when round 2 started; it must be green before the PR.
- **Code review round 2, 27 Dec: PASS, 0 Must fix, 0 Should fix, 1 FYI** (write down the GitHub result of fbb2f21: see the next line).
- **GitHub run of fbb2f21 (the last code change): green**, push run 52083929498, the whole suite on Linux.
- **Full run 2, 27 Dec, on fbb2f21**, in smaller batches, so none hit the time limit and every one gave its own summary. `tests/ops` 735; `a*` 931 (1 skipped); `b*` 301; `[c-d]*` 422 (and 2 "xpassed"); `[e-f]*` 345; `g1*` 409; `g2*` 418; `g3*` 965 (71 skipped); the other `g*` 1076; `[h-q]*` 398; `[r-s]*` 1109; `[t-z]*` with `test_db*` 741. **Total 7850 passed, 72 skipped, 2 "xpassed", 0 failed**: one more than run 1, the new test of review round 1. Ruff clean, smoke check passed.
- **Z1:** see above.
- **Plan review round 1: CHANGES NEEDED, 2 Must fix, 8 Should fix, 5 FYI.** All taken. Must fix: the callers of `run_try` in the browser test of G41 (step 2), and those of `draw_scorecard`, `scorecard_pdf`, `facts`, `top_content` and `runs_content` by line (step 4). Should fix: what "no text of our checks" means (step 1), the PR only after Gian's yes, the table of endings (choice 9), Stop in the build loop (choice 14), the sign of life while waiting for a slot (choice 12), the shared box and its numbers (step 4), and the places that make a `ScorecardRun` (step 3). FYI: choice 1 is in Gian's issue, the joined contract is tested, step 2 has two commits, the panel list names what stays, and the README names the 20 runs.
- **Plan review round 2: CHANGES NEEDED, 1 Must fix, 3 Should fix, 4 FYI.** Must fix: the callers of `scorecard_shell` were not listed (step 4). The reviewer checked them, and none needs a change. The one fix round of the plan review is used, so by the house rules Gian decides: **WAITING #231, no step may start before his answer.** The findings are already in the plan text above, but no reviewer has seen these last changes: the callers of `scorecard_shell`, `_start_box` and `verdict_line`; the endings `unable` and `interrupted` (choice 9); the place of "Built and correct: 5 of 6" (step 4); the two earlier runs of a verdict (choice 3); who waits for a slot (step 2); the plain Python of the harness (step 1); the bar for the 6 (choice 15).
