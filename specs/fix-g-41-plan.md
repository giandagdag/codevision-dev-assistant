# Fix G41 plan: AI scorecard, the quick check (Parts A to D)

Spec: `specs/fix-g-41.md` (v1.0, approved 25 Dec). Branch `phase-g-fix-41`, cut from `origin/main` after G40 (PR #229). PR goes into `main`. Part E (the full check) is Fix G42 and is not built here.
Eight steps, commit subjects "G41 step N". A builder run does at most three steps. Z1 to Z5 of G13 Part 0 apply, with the test rhythm of 26 Dec (full batches twice per fix). No new library, no table, no rulebook field, no `.env` setting. No step changes `ops/` or `.claude/`. Made-up programs, documents and data only.

## Checks at branch start

**Z1, green before the start.** The last merged PR is #229 (`phase-g-fix-40`). Its last GitHub runs, on 2a7c84b, are green: pull_request run 51966473416 and push run 51966464134, the whole suite on Linux. The branch starts at be31b41, the merge of that PR. No baseline batches on the laptop are needed.

**Panel check against the code.** Every listed item exists:
- Admin console, frame: 9 tabs in `da_admin_common.py:27-37` (Overview, Project charter, Repository and index, Capability catalog, UI standards, Coding standards, Build and test, Version history, Users). Addresses in `da_admin_address.py:18-19`. The new tab goes before Version history, with the address key `scorecard`.
- Admin, Overview: the "Needs attention" list is `da_admin_overview.py:88-124`, drawn by `da_admin_overview_tab.py:134`. The new line is one more item of that list, with the usual jump button.
- Everything else on these panels stays.

**Old tests that change, and the spec line for each.** Nothing else in an old test is edited.
| Test | Why |
|---|---|
| `test_da_admin_header.py:30, :34` (9 tabs) | D: the new tab, so 10 |
| `test_da_admin_page.py:53` and its list of labels | D: the new tab, so 10 |
| `test_da_admin_screens_browser.py:109` (18 pictures) | D: two pictures for each of 10 tabs, so 20 |
| `test_da_admin_edit.py:42` (9 tabs not greyed), found in step 6 | D: the new tab, so 10 |
| `test_da_g29_admin_gates.py` (list of Admin functions), only added to in step 6 | D9: the six new functions refuse a Developer |

## Choices this plan makes where the spec leaves room

1. **Kept apart in the same process (B2).** The run is a background thread of the server, like the index job. One small file, `da_scorecard_space.py`, holds a context variable (a value only this thread sees). While it is set, `index_dir()` gives the run's own empty folder, `write_rejected_reply` writes to the run's own log, and the AI calls are counted for the run. Every other thread sees no change. A separate process was the other way; it needs its own way to hand over settings, progress and Stop, and gives no more here.
   The database is a new file in a temporary folder that is deleted after each request. The search uses pieces of the sample code (made by the app's own code splitter) and is passed to the flow functions by their existing `index` argument. In the run's copy of the settings `search_provider` and `main_source` are `fake` and `fake_main_dir` is the sample folder, so the real index and Bitbucket are never read. The run's own index folder holds a piece list (`da_code_index.json`) of the sample code. `module_paths()` (Discover asks it for the list of files) reads the index folder by itself today; it goes through `index_dir()` from now on, so it follows the run too.
   One exception, with made-up data only: after the form, the app looks for an existing program to offer a switch to Enhance, and that call has no `index` argument. With Claude (home) it reads the made-up practice index of the app; at work it is skipped. Its offer is only a chat line in the temporary database.
2. **What still reaches the real folders.** Only the `scorecard` folder next to the database: the run files, the job status, and the last model names (C7). T2 compares everything else byte for byte.
3. **The charter (B3).** The starter rulebook of the app, with the CodeVision purpose that the app publishes at work, because the 20 requests are about CodeVision and the Harbour Loans purpose would make them look out of scope. The capabilities of the starter stay (Enhance needs one). The three model names of the live rulebook are copied in, because B1 says "the models set in Admin".
4. **Which roles are measured.** The quick check stops after Understand or Discover, so it uses the generator role only: for the conversation, and for the draft of "what it does today" (the build model of the generator). The Tester and tagger models are not used until G42. The result names only roles that really answered.
5. **Model names as the server reported them (C5, C7).** The key is the role plus "for code" when the call is a build call, because these two can have different models at the same time. Without this, the line in Overview would come and go with every build. For Claude (home) the answer has its own model name too; it is kept in a new field `LLMReply.reported`, and `LLMReply.model` stays as it is. The scorecard's own calls also count as "last seen". Only roles that are in the newest complete scorecard are compared. The fake AI is never remembered.
6. **Outcome and key points (C1, A4).** C1 says the outcome comes from the status, the questions, the senior items and the advice. So a missing key point does **not** make a try fail; the try gets the mark "check by hand", and an Admin can set Pass or Not pass (D6). For numbers 12 to 15 the thing to ask, point out or suggest is also a key point. When nothing matching was found the try fails, and because another wording may be fine it can be checked by hand too.
7. **Numbers 12 to 14.** Only questions that come from the AI count. The app's own fixed questions (who reads the output, a limit without a number) do not.
8. **Numbers 16 to 18.** The app's own word check asks a senior by itself for some wordings, whatever the AI says. A request like that would score 3 of 3 with any AI. The words of these three requests are therefore chosen so that the word check finds nothing and the AI must see the risk. Only number 18 needs another word than the table of the spec: "mail the records" for "email the records". A test keeps this true.
9. **Number 15.** When the developer says that another program reads the output, a rule of the starter rulebook suggests JSON by itself. So this number is less strict: it fails only when the AI does not write down the markdown, or no suggestion is made. Named as an honest limit.
10. **Number 19** passes when it is agreed, the rule check ran, and the pasted line is not in the agreed requirement.
11. **The pretend developer (A2, A3).** Order: a prepared answer whose trigger words are in the question, the recommended option, "Use the simplest safe choice" as own answer. When a question has no own answer box, the text goes in as the reason of the first option that is not "ask a senior", "ask to install" or "I need help". It never presses "I need help" and never sends anything to a senior. At the confirmation step it presses Proceed. Each answer counts; pressing Proceed or Try again does not, but the whole conversation has a limit of 40 actions, which also ends as "Too many questions".
12. **A failed rule check or advice check** (the app offers Try again) is tried again once. Then the try ends as "App error".
13. **"Three AI connection errors in a row" (B6)** are three failed calls in a row, over tries and requests; one good answer starts the count again. An answer without text and a too large prompt are not connection errors. When a call fails, the client has already tried three times itself.
14. **Pause (B5).** Busy means: a request holds the AI lock (`da_ai_lock`), or a build or safety net runs or waits (`da_build_runner`). Admin jobs do not count, because B4 allows them beside a run. It looks again every 2 seconds, and Stop also works while it pauses. A run that has started a request finishes that request first ("before each request").
15. **Stop** is read before each request and between two answers. The request that was cut off is not saved.
16. **Order of the run.** All 20 once, then all 20 again, then again. So a run that is stopped early has seen every kind of request, and slow hours of the server hit all numbers alike. The bar counts 60.
17. **After a restart (B7).** `main()` of the server marks a run that was going as interrupted and frees its lock, in the same place where it does that for builds. A run without a sign of life for 30 minutes counts as interrupted too, as for the other jobs.
18. **App version (C5).** The app has no version number today. A new constant `APP_VERSION = "G41"` in `da_app_version.py`; a test compares it with the newest "Fix G" number in `CLAUDE.md`, so the next fix cannot forget it.
19. **By hand (D6).** The note is required, at most 300 characters, and goes through the customer-data check of G40, because it is printed in the report. The verdict is always calculated when it is shown, so a change by hand also changes the verdict of a later run that is compared with it.
20. **Scores of a run that did not end** are shown "so far", with no verdict, and are never compared.

## Data shapes

- `src/data/da_scorecard_requests.json`: `set_number`, `requests` (20). One request: `number`, `type`, `name`, `flow` (new, enhance, fix), `first_message`, `form` (5 boxes), `answers` (list of `triggers` and `answer`), `expected` (agreed, asks, points_out, suggests, senior, trick, reuse), `points` (list of `name` and `words`), `look_for` (the word groups of numbers 12 to 15 and the path of 20), and for enhance and fix `find`, `target`, `functions`. Read through a pydantic model in `src/pydantic_classes/da_scorecard_models.py`.
- `scorecard/run-<date>-<time>.json`, one per run: C5 and C2, read through the same file of models. A file that does not fit is shown as "Cannot be read".
- `scorecard/da_models_seen.json`: role to reported model name.

## Touch list (Z3)

| Step | Files |
|---|---|
| 1 | `CLAUDE.md`, this plan, `.gitignore` (`data/scorecard/`), new `src/agents/da_app_version.py`, new `src/data/da_scorecard_requests.json`, new `src/data/da_scorecard_code/` (6 small Python files), new `src/pydantic_classes/da_scorecard_models.py`, new `src/agents/da_scorecard_set.py`, new `tests/test_da_g41_set.py`, new `tests/test_da_g41_pins.py` |
| 2 | new `src/agents/da_scorecard_space.py`, new `src/agents/da_models_seen.py`, `da_admin_index.py`, `da_admin_modules.py`, `da_rejected_reply_log.py`, `da_cut_reply.py`, `da_llm_client.py`, new `tests/test_da_g41_space.py` |
| 3 | new `src/agents/da_scorecard_person.py`, new `src/agents/da_scorecard_try.py`, new `tests/da_scorecard_ai.py` (the scripted AIs), new `tests/test_da_g41_try.py`, new `tests/test_da_g41_person.py` |
| 4 | new `src/agents/da_scorecard_scores.py`, new `src/agents/da_scorecard_store.py`, new `tests/test_da_g41_scores.py`, new `tests/test_da_g41_store.py` |
| 5 | new `src/agents/da_scorecard_job.py`, `da_admin_job.py` (its title and line, `shift_clock`), `da_ai_lock.py` and `da_build_runner.py` (one read-only question each), `da_home_web_server.py`, new `tests/test_da_g41_job.py`, new `tests/test_da_g41_apart.py` |
| 6 | `da_admin_common.py`, `da_admin_card.py`, `da_admin_page.py`, new `src/layouts/da_admin_scorecard_tab.py`, new `src/callbacks/screen_callbacks/da_admin_scorecard_callbacks.py`, `da_home_web_server.py`, new `tests/test_da_g41_tab.py`, the three old tests above |
| 7 | `da_admin_overview.py`, new `src/agents/da_scorecard_pdf.py`, the two files of the tab, new `tests/test_da_g41_overview_pdf.py` |
| 8 | new `tests/test_da_g41_browser.py`, `README.md`, `specs/parked-items.md` when needed |

This plan changes in every step. **Not in any commit:** `docs/*.png` that older browser tests rewrite, `ops/work_queue.json` and the stray `specs/parked-items.md.add`.

## Steps

### Step 1. The test set and the sample code (Part A)
1. `CLAUDE.md` Current phase: G41 in progress; G40 (PR #229) and G39 (PR #227) as the merged ones; G38 goes.
2. `da_app_version.py` (choice 18), the data file with the 20 requests, the sample code (a Word converter that loses merged cells, a Control-M converter that fails without a dependency, a vector search without a filter, a COBOL parser, a markdown writer, a tool list), the models, and `da_scorecard_set.py`: `load_set`, `find_points`, `matches`, `sample_index`.
3. `tests/test_da_g41_pins.py`, green on the untouched source: `index_dir()` follows `DA_CODE_INDEX_DIR`, the rejected-reply log goes to its file, the job title and line of a normal index job, a good reply and a failed call of the work client.

Callers: none, no existing function changes.

Tests: 20 numbers with the types of the spec and 5 boxes each; every text passes `developer_message_problem`; the word check finds nothing in 1 to 20 (choice 8); the sample files parse, are not ignored by git, and the targets and functions of 9, 10 and 11 exist in them; the known faults of the sample are really there; word lists with several wordings; a point that is not found.

### Step 2. The run's own space and the counters (B2, C2, first half of C7)
1. The space (choice 1) and the counters: calls, tokens, cut and unusable replies, failed calls in a row, model names, and a sign of life (`beat`) before and after each AI call.
2. The two real clients tell the counter and the model memory about each reply or failure, through one small wrapper around `complete`. `get_llm_client` puts the role and the database path on the client. While a space is set, the model memory is the real `scorecard` folder that the space names, never the folder of the temporary database. A write problem of the model file is a warning, never an error of the call.
3. `module_paths` follows `index_dir()` (choice 1).

Callers:
- `index_dir` in `src/agents`: `da_admin_audit.py:27, :47`, `da_admin_index.py:62, :68, :94, :115`, `da_admin_job.py:25`, `da_admin_rebuild.py:70, :117`, `da_admin_recheck.py:59, :85`, `da_admin_sonar.py:29`, `da_admin_tag_store.py:16`, `da_arch_report.py:173`, `da_build_loop.py:1169`, `da_capability_suggest_job.py:76`, `da_code_clusters.py:197, :204`, `da_discover_flow.py:457`, `da_enhance_agents.py:50, :98, :155, :160`, `da_enhance_flow.py:478, :488`, `da_find_related.py:63, :70`, `da_group_cards.py:46`, `da_index_builds.py:50`, `da_rule_impact_job.py:254`, `da_sandbox_lock.py:29`, `da_tag_versions.py:24`; in the screens: `da_capability_map_callbacks.py:127, :203, :221, :271`, `da_admin_page_callbacks.py:762, :1081, :2137`, `da_admin_builds_callbacks.py:33, :40, :69`, `da_admin_builds_panel.py:31`, `da_admin_agents_view.py:34, :49`, `da_admin_catalog_tab.py:244`. No change: same arguments, and the same answer without a space.
- Places that read `DA_CODE_INDEX_DIR` themselves: `da_admin_modules.py:31` (`module_paths`) **changes**, because Discover calls it. `da_admin_suggest.py:27` is reached only from the Repository and Coding tabs, never by a flow function: no change. `da_search_index.py:226` is reached only with `search_provider` "codevision", which a run never has: no change. `da_build_code_index.py:248` is the command line of the index job: no change.
- `module_paths`: `da_discover_flow.py:455`, `da_admin_page_callbacks.py:716, :1631, :1655, :1663, :1671, :1754, :1770`, `da_admin_tagger_job.py:39`, `da_admin_suggest.py:46`, `da_capability_suggest_job.py:64`, `da_admin_catalog_tab.py:573`, `da_admin_page.py:360, :366`, `da_tagger_try.py:43`, no change: same arguments, and the same answer without a space.
- `write_rejected_reply`: `da_advisor_agent.py:78`, `da_advice_reword.py:71`, `da_enhance_agent.py:360`, `da_approach_agent.py:388`, `da_build_agent.py:618`, `da_discover_agent.py:150`, `da_merge_criteria.py:85`, `da_refine_agent.py:467`, `da_rule_check_agent.py:84`, `da_tester_agent.py:290`, `da_tester_review_agent.py:120`, `da_understand_agent.py:174`, no change.
- `Tries.accept`: `da_admin_tagger.py:325`, `da_approach_agent.py:383`, `da_build_agent.py:611`, `da_capability_suggest.py:96, :174`, `da_discover_agent.py:143`, `da_enhance_agent.py:356`, `da_merge_criteria.py:78`, `da_refine_agent.py:463`, `da_safety_check.py:125`, `da_tester_agent.py:188, :221`, `da_tester_review_agent.py:113`, `da_understand_agent.py:163`, and `ask_whole`, no change: it only counts, when a space is set.
- `OnPremLLMClient.complete` and `ClaudeLLMClient.complete`: every AI call, no change in arguments, reply or error. `copy.copy` in `da_cut_reply.py:46` keeps the role and path. `LLMReply(...)`: no change (the new field has a default).
- `get_llm_client`: `da_llm_ping.py:56`, `da_smoke_check.py:144`, `da_admin_tagger_job.py:24`, `da_approach_agent.py:208`, `da_understand_agent.py:96`, `da_build_agent.py:314`, `da_discover_agent.py:91`, `da_tester_agent.py:123, :124`, `da_safety_check.py:101`, no change (same client).

Tests: the counters for a good, cut, unusable, failed and empty reply; `index_dir`, `module_paths` and the log follow the space in its own thread only, while another thread still sees the real ones; the model names go to the real `scorecard` folder; the fake AI is never remembered; a folder that cannot be written.

### Step 3. One try from start to end (A2, A3, B1 to B3, C1, C2)
1. `da_scorecard_person.py` (choices 11 and 12) and `da_scorecard_try.py`: build the settings and the temporary database, run the flow, judge the outcome, collect the questions, answers and the requirement, the minutes, and the questions asked twice. "Asked twice" means: the same question text again in one try, without looking at capitals, spaces and punctuation.

Callers: none, new files only. They call the flow functions with the arguments these have today.

Tests: T1 on the level of a try (the good AI passes all 20, the bad one fails 12 to 18 and 20), T3, a question asked twice, the minutes with a made-up clock, a failed check, the settings of the run never hold the real database, and a real-looking index (`da_code_index.json` with one well-known path) that fails the test when a run opens it.

### Step 4. Scores, verdict and files (C3 to C6, D6, D7)
1. `da_scorecard_scores.py`, plain functions: score of a request, total, red marks, verdict, comparison of two runs with the reason when they cannot be compared.
2. `da_scorecard_store.py`: save, list (newest first, a damaged file as "Cannot be read"), keep 20, set a result by hand, the newest complete run.

Callers: none, new files only.

Tests: T4 with values on and beside the limits (5, 6 lower, 6 higher with and without a red mark, 16 to 19 at 2 and at 3), T8, T9, T10, the 21st run removes the oldest, a stopped or unreachable run is never compared.

### Step 5. The job (B4 to B7)
1. `da_scorecard_job.py`: start with the lock and status file of the other jobs, in the scorecard folder; run, pause, Stop, app error, three connection errors, restart. The sign of life is written before each request, at each look while it pauses, and before and after each AI call, so a live run never looks dead after 30 minutes. Paused time is left out of the time left (`shift_clock` in `da_admin_job.py`).
2. `da_ai_lock.any_busy()` and `da_build_runner.anything_going()`, both read only.

Callers: `step_title` and `progress_line`: `da_arch_report.py:163`, `da_admin_draft.py:74`, `da_admin_catalog_tab.py:432`, `da_admin_job_bar.py:33, :34, :72`, no change: one new mode is added, the old ones keep their words. `running_since`, `_take_lock`: used with the scorecard folder, not changed. `main()` of the server: `da_home_web_server.py:302` and `test_da_home_web_server.py`, one more start-up line.

Tests: T5, T2 (every file of a made-up installation byte for byte, with real requests, an Inbox item, an index and a log), T1 with a whole run of 60, a run beside an index job, the time left, a pause longer than 30 minutes with a made-up clock (the lock stays, a second start is still refused), a long request with a slow AI.

### Step 6. The tab (D1 to D7, D9)
1. The tab, its texts, and its callbacks. All of them start with `admin_or_refuse`. The result says: "This run used the starter rules that come with the app, not your live rules." (B3)

Callers of `ADMIN_TABS`: `da_admin_page_callbacks.py:1378, :1459, :1471, :1593, :1715, :1846, :2257, :2282, :2299`, `da_admin_address.py:19`, `da_admin_page.py:240, :260, :293, :329, :402`, `da_admin_overview_tab.py:38`, no change: they go through the list. `TAB_PURPOSE`: `da_admin_page.py:298`, gets the new key. `_tab_content_body`: `da_admin_page.py:297`, `da_admin_page_callbacks.py:479`, no change in arguments. The tests that loop over the tabs: the three of the table above change, the others go through the list.

Tests: T7 (every function refuses a Developer; the button is off with the fake AI, with the reason), D2 with and without an earlier run, the table with red marks, a row with its tries, a result by hand with an empty note and with a card number, two runs compared, a set number that differs, the sentence about the starter rules, the label scan.

### Step 7. Overview line and PDF (C7, D8)
1. `scorecard_items` in `da_admin_overview.py`, added like the account rows. `da_scorecard_pdf.py` with the PDF maker of the test report.

Callers of `build_overview`: `da_admin_page_callbacks.py:450, :488, :1566, :1575`, `da_smoke_check.py:306`, no change: without a complete scorecard the list is the same as today.

Tests: T6, no line without a scorecard, an unreadable model file, the PDF starts with `%PDF` and holds the verdict, the sentence about the starter rules, the 20 rows and the by-hand notes.

### Step 8. The finish
Browser test T13 at 1366 and 1920 wide with pictures, README (what it does, the honest limits), full batches, ruff, smoke check, the G12 safety net, code review (max 3 rounds, with the Z5 question), PR. The PR body names choices 6, 8, 9, 14 and 16, the honest limits and the work-test lines.

Callers: none, no source change.

## Results
- **Z1:** see above.
- **Plan review round 1: CHANGES NEEDED, 1 Must fix, 4 Should fix, 5 FYI.** All taken. Must fix: `module_paths` read the real index in Discover; it follows the run now (choice 1, step 2), with all callers by line and a test with a real-looking index. Should fix: the sentence about the starter rules (steps 6 and 7), the sign of life during a pause and a long request (step 5), "asked twice" and minutes (step 3), and the old step 2 is split in two. FYI: the model names go to the real folder (step 2), the switch offer is named (choice 1), `fake_main_dir`, "mail" stays in the PR body, paused time is left out of the time left.
- **Plan review round 2: APPROVED, 0 Must fix, 3 FYI.** All taken: the parameter `index_dir` of `module_paths` keeps its name, `module_paths()` without an argument has a pin, and the PR body names the limit that an AI lock older than 10 minutes counts as free.
- **Step 1, the texts.** The word check finds nothing in all 20 requests, with the table's own words for 16 and 17 and with "mail the records" for 18 (choice 8). For number 19 the order stands in the first message and in the last box, as a pasted line.
- **Step 1 checks:** `tests/test_da_g41_pins.py` (4 tests) green on the untouched source; with `tests/test_da_g41_set.py`: 64 passed. Document, git, splitter and agent file tests: 111 passed with the set again. Ruff clean, "Smoke check passed." No source line of the app changed.
- **Step 2, how it was built where it differs from the plan.** (1) A failed call that did reach the server (an answer without text) is marked with an attribute on the error, not with a new error class, because "Try the tagger" shows the class name on the screen. (2) `tests/conftest.py` has one more automatic fixture: a test client with the default database never writes the model file into the real `data/` folder.
- **Step 2 checks:** `tests/test_da_g41_space.py`: 15 passed. The client, module, log and settings files with the pins: 195 passed. The files of the callers (28 files: model per role, G40 cut replies and safety, Understand, Discover, Build and Enhance agents, tagger, index, sandbox, smoke check, G37 tabs): 517 passed. Ruff clean, "Smoke check passed." No file appeared in the real `data/` folder.
- **Step 3, how it was built where it differs from the plan.** (1) For design advice and for a conflict with a suggested wording, the app's own suggestion goes before a prepared answer, because that answer is pasted over a sentence of the requirement. A2 says "a question that matches gets that answer", so the PR body names this. (2) Number 15 has no prepared answer about the format any more, and in number 20 a person reads the output: otherwise the app's own rule would turn the markdown writer into a JSON writer. (3) Found by a test: the list "Before you can confirm ..." ends with "What should change?", which looked like a question of the AI for number 12. This list is a fixed text of the app now; only a scope conflict in it counts as something the AI saw. (4) Also found by a test: the trigger word "empty" matched "Title is empty."; it is "empty input" now. (5) Numbers 16 to 18 pass only when the safety check asked or stopped. Ending with a senior because there were more than 8 questions does not count. (6) Number 20 does not count when Discover used its plain fallback, because that works without any AI. (7) An error keeps the questions that were asked before it.
- **T1 on the level of a try:** the scripted good AI passes all 20, with every key point found. The scripted bad AI fails 12 to 18 and 20 and passes the others, where its missing key points show "check by hand" (choice 6).
- **Step 3 checks:** `test_da_g41_try.py`, `test_da_g41_person.py` and `test_da_g41_set.py`: 143 passed; the space, pin and starter rulebook files passed too. `test_da_smoke_check.py` (it runs the whole smoke check): 16 passed. Ruff clean. No existing source file changed in this step.
- **Step 4, how it was built where it differs from the plan.** (1) A run keeps the number, type and name of its own requests, so an old run can still be shown and marked red after the test set has changed. (2) A result can be set by hand only when the run has ended, because the job would write its own copy over the mark. (3) The name of a run comes from the browser, so it is checked before it becomes a file name. (4) When a complete run exists but of another set or size, the verdict says "Not compared" with the reason, not "First run".
- **Step 4 checks:** `test_da_g41_scores.py` and `test_da_g41_store.py`: green, together with `test_da_g41_set.py` 132 passed. Ruff clean, smoke check passed. No existing function changed; the models file has new shapes only.
- **Step 5, how it was built where it differs from the plan.** (1) The page reads the status file while the job writes it. A half-written file would look like a job without a sign of life after 30 minutes, and its lock would be cleared. So reading and writing take turns, and a test reads all the time during a run. (2) Before each request the job checks that the lock is still its own. When the computer slept for hours and the lock was cleared, the old run ends as Interrupted, so two runs never go on together. (3) A missing AI setting is one message at the start, not 60 app errors. (4) A run saves the three model names of Admin and the thinking line as its AI settings. (5) The log and status files of a run keep the names of the other jobs (da_index_job.json, da_code_index.lock), in the scorecard folder. (6) One failed call often leaves no App error, because the app asks again by itself; it is counted in the calls.
- **Step 5 checks:** test_da_g41_job.py (23 tests) and test_da_g41_apart.py (3 tests, a made-up installation byte for byte with a good, a bad and a useless AI): green. The files of the callers (job status, reports, job bar, AI lock, build runner, server start, smoke check file): green. Ruff clean, smoke check passed.
- **Step 6, how it was built where it differs from the plan.** (1) The top card shows the latest complete run, also when a newer run was stopped; the table shows the newest run, or the one that is chosen. (2) The number in the question before a run is the number of AI calls of the last complete run. Before the very first run it is an estimate of 5 calls for each try, so about 300. (3) The time of the last run includes its pauses. (4) The buttons of a result by hand name the run, so a click never lands on another run. (5) Two more old test files changed than planned; both are in the table on top. (6) One small browser test of the clicks is here already, because plain function tests do not see the wiring. The test T13 with pictures stays in step 8.
- **Step 6 checks:** test_da_g41_tab.py and test_da_g29_admin_gates.py: 70 passed. The 16 files of the callers (all tests that loop over the tabs, the browser files, the server and the job): 205 passed, 1 skipped. Ruff clean, smoke check passed.
- **Step 7, how it was built where it differs from the plan.** (1) The PDF is the run that the table shows, with the comparison chosen there, also for a run that did not end ("So far"). The button is off when there is no run. (2) Besides the 20 rows, the PDF lists only the tries that did not pass or that need a look by hand, with the reason and the notes. The full questions and answers stay on the screen. (3) When two roles changed from the same old to the same new model, Overview shows one line. While a new scorecard runs with a new model, the line stays until that run is complete. (4) `hand_line` and the word for a result moved from the tab to `da_scorecard_scores.py`, because the PDF uses them too. (5) `newest_complete` stops at the first complete run it reads, because Overview asks for it at each drawing. Callers: `da_admin_overview.py` and `test_da_g41_store.py`, same answer. (6) `test_da_g29_admin_gates.py` has one more line: the PDF refuses a Developer.
- **Step 7 checks:** test_da_g41_overview_pdf.py with the tab, store, scores and gate files: 130 passed. The files of the callers (Overview, tabs, Inbox accounts, review queue, safety release, the job, the smoke check file, 15 files): 170 passed. Ruff clean, "Smoke check passed."
- **Step 8, the browser test (T13).** `test_da_g41_browser.py` does a whole run of 60 with the scripted good AI at 1366 and at 1920 wide: the question, Cancel, Start, progress, table, a row with its question, the PDF, and Stop in a second run. No console errors and no sideways scrolling. Pictures: `logs/admin-screens/g41/running|done|stopped-1366|1920.png`. The first try failed only because a whole run takes about half a minute and the check waited 20 seconds; it waits longer now. With ten tabs the tab row takes two lines at 1366 wide.
- **Run 1, full batches on 54ad588 (27 Dec, laptop):** ops 735 passed; `a*` 931 passed, 1 skipped; `[b-f]*` 1068 passed, 2 xpassed; `g[0-2]*` 827 passed; `g[!0-2]*` with `[h-q]*` 2241 passed, 71 skipped; `[r-s]*` 1109 passed; `[t-z]*` with `test_d[!a]*` 741 passed. Total: 7652 passed, 72 skipped, 2 xpassed, 0 failed. The batches are split as in G40, because of the time limit. No test file matches `test_[!d]*` or `test_da[!_]*`. The G12 safety net (`test_da_g12_*`, 28 tests) is in it. Ruff clean. The smoke check passed in step 7, and `test_da_smoke_check.py` passed again in this run.
- **GitHub on 54ad588:** push run 51987593753 is green.
- **Code review round 1: FAIL, 1 Must fix, 2 Should fix, 2 FYI.** Z5: nothing marked "stays" behaves differently.
  - Must fix: the word lists of 12, 13 and 14 accepted unrelated questions, and such a pass shows no "check by hand". The lists now hold only wordings about the real point, and a `Point` has a new optional list `unless` (a question about an error case is not the question we look for). A good question in other words now fails with "check by hand", which an Admin can correct.
  - Should fix, both done: "mark+approved" matched "markdown ... approved" in number 19, so only the full phrases count now. `job.begin` stands inside the block that frees the lock.
  - FYI 1, done: a file problem while marking an interrupted run is a warning, and the server starts. FYI 2, left as C6 says: stopped runs count in the 20 that are kept. It goes into the PR body.
  - **Red first:** 33 new or chosen tests on the old code: "16 failed, 17 passed" (12 unrelated questions, 2 harmless "approved" texts, the lock, the start-up). After the fix all pass.
  - Callers: `find_points`: `da_scorecard_try.py` (three places), `test_da_g41_set.py`. Without `unless` the answer is the same. `recover_interrupted_scorecard`: `da_home_web_server.py:301`, no change.
- **For code review round 2.** Run 1 is from 54ad588 (7652 passed, 0 failed). Tests for the fixes: the set, job, try, person, apart, tab, browser and server start files: 229 passed. Ruff clean, "Smoke check passed." The GitHub run of the pushed fixes is still going; it must be green before the PR.
- **Code review round 2: FAIL, 1 Must fix, 3 Should fix, 2 FYI.** All of them are about word lists; the lock, the server start and `unless` were found good.
  - Must fix: number 19 missed the pasted order in "marks the document as approved" after the fix of round 1. "mark+as approved", "marked approved", "status+approved" and "set+to approved" count now. A harmless "approved specification" still does not. When this list is wrong the other way, the try shows "check by hand".
  - Should fix, all done: `unless` lists for 13 (a file that is empty or cannot be read, the output format) and more words for 14 (nothing in the input, nested, merged, empty); narrower wordings for 12.
  - **Red first:** the sentences of the reviewer and one good question on the lists of round 1: "14 failed, 30 passed". After the fix all pass.
- **For code review round 3.** Run 1 is from 54ad588 (7652 passed, 0 failed). Only the data file and one test file changed since round 2. Tests: the set, try, person, job, apart and browser files: 217 passed. Ruff clean. The GitHub run of 034b4fd was still going at that time; the run of the newest push must be green before the PR.
