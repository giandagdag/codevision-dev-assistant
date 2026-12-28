# Fix G45 plan: text from people, files and code is information, never orders

Spec: `specs/fix-g-45.md` (v1.0, approved 28 Dec 2026). Branch `phase-g-fix-45`, cut from `origin/main` at be2d86a (the merge of G43, PR #241).
Commit subjects "G45 step N". The PR goes into `main`; the chief merges. No new library, no change in `ops/` or `.claude/`.

## Checks at branch start

**Green before the start (Z1).** The last merged PR is #241 (`phase-g-fix-43`). `ops/ci_failures.py phase-g-fix-43` at 80382c4: pull_request run 52187668925 success, push run 52187664603 success, no failure lines. No laptop baseline is needed.

**Section 3 of the spec against the code.** All 26 prompt files, the four prompts written in Python and every block that Python adds were read. Every listed item exists. Details that the spec does not spell out:

| Found | What the plan does |
|---|---|
| `{{consumer}}` in the advisor prompt is on neither list | Stays outside. `output_consumer` is one of six fixed words (`da_request_record_models.py:66`), never typed text: a value the app makes |
| `{{out_of_scope}}` has two meanings: the charter's list in `understand` and `rule_check`, the request's own list in `advisor` | Outside in the first two (Admin's rules), `{{info:out_of_scope}}` in `advisor`. G45-3 checks this, because the short list alone cannot see the difference |
| The "Fix this" note of the second try of the tests (`da_test_expectations.reason_for_writer`) is on neither list. It is the app's own order plus lines that quote the AI's first test file | The quoted lines become information; the order above them stays outside |
| The retry notes ("Your previous reply was not accepted, for these reasons") are on neither list | Stay outside: they are the app's own checks and must stay an order. They can quote a short name from the AI's reply. Asked of the plan review |
| `developer_lines` in `build_code_prompt` (`da_build_agent.py:461`): the app's own order "Lines 40 to 44 were written by the developer. Do not change them unless the failure report needs it" (`da_refine_merge.py:60`). It is glued to the end of `current_text` today | Stays outside, as an order of the app. It gets its own marker `{{developer_lines}}` directly after `{{info:current_text}}`, so it stands after the end line. A test proves that place |
| The failure text of `build_code` holds repair advice of the app (`ERROR_ADVICE`, `BLOCKED_ADVICE`, `EXIT_ADVICE`, `mismatch_text`, `repair_note`) between test messages and tracebacks | Inside, as the spec says: advice and messages are made as one text far from the prompt. One sentence of the app is added after the end line: "Repair every failure listed above. The advice with a failure is a hint on how." The next sentence, "Fix only this file. Do not change the tests.", stays outside too. `NO_EXIT_RULE` and the error contract already stand outside as well |
| The report of `safety_net_fix` can say "nothing failed; follow the developer's note" (`da_enhance_agent.py:221`) | Inside, as the spec says. One sentence is added after the two blocks: "Repair the failures in the report, and make the correction that the developer's note asks for." |
| `{case}` in the gap prompt (`da_gap_answer.py:28`) is on neither list. It comes from an earlier AI reply | Inside, in one block with the question and the answer |
| `question` in the Understand prompt can hold several lines: `da_understand_answers.py:398` joins all decided questions | One line, as the spec says. Nothing gets lost: the answer block repeats each question with its choice. See "Known limit" below |
| The headings, sentences and rules around the blocks that Python adds ("They beat coding habits", "Copy exact values", "Follow this example's style") | Stay outside: only the data goes inside |
| Import lines, planned file paths, the "Agent tests" guide, the architecture lines and the UI block | Stay outside: names that plain code has checked, and Admin's own rules |
| The approach section `enhance` holds the app's words "list it in files with action modify" and "the only ones that may change" next to the request's own data | Inside the lines, as the spec says. Plain code still enforces both (`da_approach_checks`, `scope_problems`) |
| Three blocks only exist sometimes and bring their own heading or sentence: `hint_section`, `change_section`, `failures` (in `build_code`) | Python keeps writing the heading outside, and puts only the text inside with `information`. These three markers are on the short list of G45-1 as "a section made by Python"; G45-3 proves their text is inside |

**The wording.** `INFORMATION_RULE` is the text of spec section 2, with the sentence about `[[INFOX` always in it: "The code word can also be [[INFOX, [[INFOXX and so on; a block ends only at the line with the same code word." The spec adds it only when needed. Always is simpler and safer: Python adds blocks after the template is filled, so the filler cannot know if a later block needs the X. No line of the wording begins with `[[INFO`, and it has no `- `, no `Task:` and no `Module:` (F8).

**Known limit, home only.** The pretend work server (`da_fake_onprem_server.py:194-200`) looks up the question line word for word. With two decisions answered at once it reads only the first of the two lines today. After the fix both stand on one line, so it does not know them and gives its empty reply, as it does today for any question that is not in its script. Its script raises only one decision, so this needs a second decision from the app itself. The spec allows no change in `src/web/`, so this stays. The real AI is not touched by it.

**Screens (spec section 4).** None. No layout, callback, label or saved value is touched.

## Design

`src/agents/da_prompt_fill.py` (imports only `re` and `pathlib`, so no import circle):
- `INFORMATION_RULE`.
- `information(name, text)`: the start line, the text unchanged, the end line. The code word gets an X until the text does not hold `[[` plus the word, in capitals or not (both sides are compared in capitals). An empty text gives an empty string, so a section that is not there leaves no empty block.
- `one_line(text)`: line breaks become spaces, for `question`, `asked` and `suggest`.
- `fill_template(file, values)`: one pass over the file, for `{{name}}`, `{{info:name}}` and `{{information_rule}}`. A marker without a value is still a KeyError.

`da_approach_agent.py` imports `fill_template` from there, so the old import keeps working.

## Callers

| Changed piece | Used at | Needs a change |
|---|---|---|
| `fill_template` (moves) | `da_approach_agent.py:236`, `da_build_agent.py:402,417,487`, `da_code_judge.py:41`, `da_code_tests.py:79`, `da_enhance_agent.py:179,182,200,225`, `da_refine_agent.py:143,153,182`, `da_tester_agent.py:134,148`, `da_tester_review.py:629`; `test_da_enhance_agent.py:13` | no: same name, same arguments, same import |
| Own fillers replaced by it | `da_understand_agent.py:134`, `da_discover_agent.py:110`, `da_merge_criteria.py:107`, `da_advisor_agent.py:57`, `da_rule_check_agent.py:58-62`, `da_rule_impact_ai.py:60-63`, `da_safety_check.py:106`, `da_advice_reword.py:58-61`, `da_admin_tagger.py:83`, `da_capability_suggest.py:58,140` | yes, step 2. The `_PLACEHOLDER` patterns there go away; nothing else uses them |
| `guidance_block` | `da_approach_agent.py:239`, `da_build_agent.py:497`, `da_refine_agent.py:143`, `da_tester_review.py:632`; `test_da_guidance.py` | no: an empty text still gives "" |
| `golden_block`, `required_results_block`, `criteria_for_cases` | `da_build_agent.py:417,494,495`; no other use | no |
| `reason_for_writer` | `da_build_loop.py:585,740` (both go into the prompt of `write_tests`); `test_da_test_expectations.py:67` | no |
| `format_enhance`, `_previous_section`, `_decisions_section` | `da_approach_agent.py:227-230`; `test_da_g38_pins.py:129`, `test_da_g38_background.py:138`, `test_da_enhance_approach.py:128,139`, `test_da_approach_g19_lists.py:124` | no: their text does not change, the lines come from the prompt file |
| `_change_section` | `da_approach_agent.py:231` | no |
| `build_prompt` of Discover | `da_discover_agent.py:129`; `test_da_discover_agent.py:73,82,85` | no |
| `build_explain_prompt`, `build_describe_prompt` | `da_refine_agent.py:239,277`; no test calls them directly | no |
| `build_code_prompt` (same arguments) | `da_build_loop.py:1083`; `test_da_build_agent.py:125-252`, `test_da_admin_ui_standards_fix3.py:83`, `test_da_arch_layer_text.py:82-85`, `test_da_enhance_build_script.py:67,119`, `test_da_g15_error_contract.py:70,74`, `test_da_g21_exit_prompts.py:45,93`, `test_da_golden_example.py:60,71`, `test_da_guidance.py:81`, `test_da_required_results.py:133`; the rebuild with his lines: `test_da_refine_picks.py:60` | no source change. `test_da_build_agent.py:148` changes, see below |
| `build_net_fix_prompt`, `build_today_prompt` | `da_enhance_agent.py:243,300`; `test_da_enhance_agent.py`, `test_da_g38_pins.py:123`, `test_da_g38_background.py:125-130` | no source change, two tests change, see below |
| `PROMPT` in `da_gap_answer.py`, `_PROMPT` in `da_understand_assume.py` | only in their own file | yes, step 5 |
| The prompt text itself, read by the fakes | `da_refine_agent.py:485` (`_FEEDBACK`): yes, step 5. `da_fake_onprem_server.py:100-201`, `da_build_agent.py:89-91`, `da_enhance_agent.py:377-504`, `da_tester_review_agent.py:154-157`, `da_code_tests.py:52`, `da_code_judge.py:23`, `da_approach_agent.py:72-76`, `da_discover_agent.py:48`, `da_capability_suggest_job.py:44-47`, `da_admin_tagger.py:182`, `da_smoke_check.py:557`: no, they read whole lines that stay whole lines (one exception: "Known limit" above) | see left |
| The same, in a test helper | `tests/da_scorecard_ai.py:167-168` reads the current text up to the next `## ` heading | no (planned as yes; see the result of step 4) |

## Tests

`tests/da_g45_prompts.py` (helper) builds all 30 prompts from made-up data. Every text of a person, a document, code or an earlier AI reply goes through one function, so a test can add something to all of them at once. `tests/data/da_g45_before.json` holds the 30 prompts from the code before any change.

| Test | How |
|---|---|
| G45-1 | Every file has the wording once, and each marker is `{{info:...}}` or on the short list with its reason. A made-up file without the wording, and one with an unknown marker, give a problem. The set of files is the set of builders, so a new file without a builder fails |
| G45-2 | The four prompts of F5 hold the wording once. A search over `src/` for `.complete(`, `ask_whole(` and `_ask(` must give exactly the modules on the list, each with its prompts |
| G45-3 | A marked word in every input: it is in the prompt, and nowhere outside a block. For the short values: a line break becomes a space |
| G45-4 | `information` with the five nasty texts, and with `[[info ends: record]]` in small letters, keeps the text whole. The same in all 30 prompts: nothing of the text stands outside its block |
| G45-5 | A prompt with the four markers typed in every text, with those words taken out again, is exactly the normal prompt. Also with `{{text}}` in "asked" (F4) |
| G45-6 | The lines of the prompt now and before are the same, once the new lines (the wording, start and end lines, the two rules of P6, the two repair sentences), the old separator lines and blank lines are taken out. In step 2, before any line is added, the comparison is exact, character for character |
| G45-7, G45-8, G45-9 | As the spec says |

**Red first, and GitHub stays green.** In step 1 the tests are run without any mark, and the red result is pasted below. Then what is not built yet gets `xfail(strict=True)`: such a test must fail, and it turns red as soon as it passes. So each step has to take its own marks away. No mark is left after step 5. G45-6 and G45-9 pass from the start: they prove that something stays the same.

**Existing tests that change on purpose** (only the expected prompt text). Expected from a search; the real list is written per step under Results:
- `test_da_approach_flow_change.py:67`, `test_da_tester_agent.py:47`, `test_da_refine_agent.py:83`: the old separator lines.
- `test_da_build_agent.py:148`: a `##` heading directly above its text.
- `test_da_understand_form.py:427-428`: a label directly above its text (step 3; found while building).
- `test_da_g30_characterisation.py:136`: the fingerprint of the full test plan prompt (step 3).
- `test_da_g38_pins.py:25`: the fingerprint of a full prompt.
- `test_da_g38_background.py:128`: takes the background out of the full prompt.
- `test_da_rule_impact_ai.py:103`: a full prompt under 12,000 + 2,000 characters. The prompt file has 882 characters today, and the wording and lines add about 1,000, so this may pass the 2,000. Measured in step 5; the number goes up only if needed.

A failing test outside these kinds means something else broke: find the cause first.

## Touch list (Z3)

| Step | Files |
|---|---|
| 1 | this plan, `CLAUDE.md`, `src/agents/da_app_version.py`, `tests/da_g45_prompts.py`, `tests/data/da_g45_before.json`, `tests/test_da_g45_information.py` |
| 2 | `da_prompt_fill.py` (new), `da_approach_agent.py`, `da_understand_agent.py`, `da_discover_agent.py`, `da_merge_criteria.py`, `da_advisor_agent.py`, `da_rule_check_agent.py`, `da_rule_impact_ai.py`, `da_safety_check.py`, `da_advice_reword.py`, `da_admin_tagger.py`, `da_capability_suggest.py`, the prompts `tagger`, `group`, `merge`, the new test file |
| 3 | the prompts `safety`, `understand`, `rule_check`, `advisor`, `advice_reword`, `merge_criteria`, `discover`, `test_plan`, `test_case`; `da_discover_agent.py`, `da_understand_agent.py`; tests |
| 4 | the prompts `approach`, `build_contract`, `build_tests`, `build_code`, `build_code_tests`, `build_judge`, `tester_review`; `da_approach_agent.py`, `da_build_agent.py`, `da_guidance.py`, `da_golden_example.py`, `da_required_results.py`, `da_test_expectations.py`; tests |
| 5 | the prompts `safety_net`, `safety_net_fix`, `refine_lane`, `refine_repro`, `refine_revision`, `today`, `rule_impact`, `tagger`, `group`, `merge`; `da_refine_agent.py`, `da_enhance_agent.py`, `da_gap_answer.py`, `da_understand_assume.py`; tests |
| 6 | this plan, findings of the review |

**Not in any commit:** `docs/*.png` that browser tests rewrite, `ops/work_queue.json`, the stray `specs/parked-items.md.add`.

## Steps

1. **Before texts, red tests, Current phase.** The helper and the "before" file from untouched code; all tests, red, result pasted here. The Current phase lines of `CLAUDE.md` and `APP_VERSION` "G45" go here and not in the last step: the house rules want Current phase first, and `test_da_g41_set.py:215` wants the two to agree. Proof: G45-6 and G45-9 pass, the rest is red for the right reason; `test_da_g41_set.py`, `tests/ops/test_ops_status.py`.
2. **P1 to P3.** The new file, and one filler for all prompts. No prompt has information lines yet, so all 30 prompts must be equal to the "before" file character for character (only `question`, `asked` and `suggest` with a line break may differ, and the made-up data has none). The unit tests of `information` and the F4 case of G45-5 turn green. Proof: the tests of all changed modules.
3. **P4 and P6 for the request prompts:** safety, understand (each with its extra rule), rule_check, advisor, advice_reword, merge_criteria, discover, test_plan, test_case. Proof: G45-1 to G45-5 for these nine, G45-7, G45-8, and the tests of their callers.
4. **P4 and P5 for approach, build and the tester review,** with the blocks of F6 (senior guidance, golden example, required results, requirement lines, failures, "Fix this") and the place of `developer_lines`. Senior guidance also goes to `refine_lane`, whose own lines come in step 5. Proof: G45-1 to G45-5 for these seven, and the tests of all callers.
5. **P4 and P5 for the rest:** safety net, refine, today, rule_impact, tagger, group, merge, the four prompts of F5, `_FEEDBACK`. In the today prompt `{{code}}{{background}}` stand on one line; the two blocks go on separate lines. Proof: no `xfail` mark left, and the tests of all callers.
6. **Checks, code review, PR.** The 5 test batches (run 1), ruff, smoke check, green GitHub run, `git diff --stat origin/main...HEAD` (spec section 8), code review (max 3 rounds), run 2 if source or tests changed, the PR with the honest limit of spec section 9 and "before score: not run yet".

After steps 1 to 5: the tests of the step, `ruff check .`, the smoke check, commit, push. At most 3 steps per builder run, so steps 4 to 6 come in the next run.

## Results

**Plan review round 1:** 2 Must fix (the order about his own lines would have come inside a block; callers missing in the table), 6 Should fix, 4 FYI. All twelve are handled above. The reviewer agreed that the retry notes and `consumer` stay outside and that the `[[INFOX` sentence is always in the wording.
**Plan review round 2:** APPROVE, 0 Must fix. 1 Should fix (`test_da_g30_characterisation.py` was missing in the list of tests that change; added). 2 FYI: the two repair sentences are named in the PR text, and `da_enhance_agent.py:178` is touched in step 5 so that the background block does not begin with blank lines.

**Step 1 (28 Dec, laptop).** The "before" file was saved from the code of be2d86a; no file in `src/` had changed yet except the version number.
- Red first: `pytest tests/test_da_g45_information.py --runxfail` (the marks are ignored): **123 failed, 66 passed**. The reasons are the expected ones, for example `['the shared wording is not there once', ...] == []`, `"ZEBRA" not in outside(prompt)` and `No module named 'agents.da_prompt_fill'`.
- Passing from the start: G45-6 (30), G45-5 for the 30 prompts, G45-9 (2), the scripted "stop" of G45-7, the list of modules, the list of files, and the made-up prompt file of G45-1. They prove that something stays the same, or test the test. The case that shows the F4 bug is red.
- With the marks: 66 passed, 123 xfailed. `test_da_g41_set.py` and `tests/ops/test_ops_status.py`: all passed.
- `ruff check .`: all checks passed. Smoke check: "Smoke check passed."
- The search of G45-2 also finds `da_smoke_check.py`, which sends a fixed text; it is on the list with that reason.

**Step 2, P1 to P3 (28 Dec, laptop).**
- Exact comparison, before any line is added: all 30 prompts are equal to the "before" file, character for character ("different: [] of 30").
- Three tests turned green and lost their mark: `information` with the nasty texts (G45-4), the F4 case (G45-5), and the line break in a short value (G45-3, planned for step 3; it needs only `one_line`). One small test was added for F8: the wording holds no `- `, and no line of it looks like a block or a task line.
- The tests of all changed modules and their callers, 29 files: 533 passed, 120 xfailed. No existing test changed. `ruff check .`: all checks passed. Smoke check: "Smoke check passed."

**Step 3, P4 and P6 for the nine request prompts (28 Dec, laptop).**
- `pytest tests/test_da_g45_information.py`: the 38 marks of these nine prompts and of the two extra rules are gone and pass. 82 tests still wait for steps 4 and 5.
- Three existing tests changed, only the expected prompt text:
  - `test_da_tester_agent.py:47`: the old separator lines around the typed case.
  - `test_da_g30_characterisation.py:136`: the fingerprint of the full test plan prompt, after G45-6 passed for `test_plan`.
  - `test_da_understand_form.py:427-428`: a label directly above its text ("Already decided by the developer:"). It was not on the list. It is the same kind as a `##` heading directly above its text: the start line now stands between them.
- The new test file with 26 test files of the changed prompts and their callers: 566 passed, 1 failed (the fingerprint above), 82 xfailed. 18 more files of flows that use these prompts: 415 passed, 1 failed (the label above). After the two corrections, 11 files, with these two and the scorecard and smoke check tests: 276 passed.
- `ruff check .`: all checks passed. Smoke check: "Smoke check passed."

**Step 4, P4 and P5 for approach, build and the tester review (28 Dec, laptop).** The GitHub run of step 3 (b67d1e1, run 52202402980) is green.
- `pytest tests/test_da_g45_information.py`: the marks of these seven prompts, of the F6 blocks and of the place of `developer_lines` are gone and pass. 52 tests still wait for step 5.
- Two existing tests changed, only the expected prompt text, both on the list above: `test_da_approach_flow_change.py:67` (old separator lines) and `test_da_build_agent.py:148` (a heading directly above its text).
- `tests/da_scorecard_ai.py` did not need its change after all. The helper reads one function up to the next `## ` heading, and that heading comes from `scoped_view`, which stands inside the block. With the planned change four tests failed (`test_da_g41_apart.py`, two in `test_da_g42_build.py`, `test_da_g42_run.py`); with the old line back all 60 tests of these files pass.
- **Found while building, for the code review:** for an Enhance target, `scoped_view` (`da_enhance_build_checks.py:24`) makes the current text. It holds the app's words "the only code you may change" and "do not change" as headings between the code. They now stand inside the lines, as the spec says for current_text. This is the same choice as for the `enhance` section of the approach: plain code still refuses an edit outside the scope (`scope_problems`, called in `da_build_loop.py`).
- Tests of the callers: 849 tests from `test_da_ap*` to `test_da_d1*` and four Admin files: 846 passed, 1 skipped, and the two failures above, which pass after the change. Two more sets, `e` to `g` and `r` to `t`, were too large for one command and were stopped by the time limit: no failure up to `test_da_g36_browser.py` and up to `test_da_tests_tab_report.py`. The callers after those points (G38, G40, G41, G42, guidance, golden example, on-prem client, model per role) were run on their own and pass. The whole suite runs on GitHub for this push, and on the laptop in step 6.
- `ruff check .`: all checks passed. Smoke check: "Smoke check passed."

**Step 5, P4 and P5 for the rest (28 Dec, laptop).** The GitHub run of step 4 (038f59d, run 52213624577) was still running at this push.
- `pytest tests/test_da_g45_information.py`: 190 passed. No `xfail` mark is left, and the helper that set the marks is gone.
- Three existing tests changed, only the expected prompt text, all on the list above: `test_da_refine_agent.py:83` (old separator lines), `test_da_g38_pins.py:25` (the fingerprint of the full today prompt, read again after G45-6 passed for `today`) and `test_da_g38_background.py:128` (takes the background block out of the full prompt).
- `test_da_rule_impact_ai.py:103` did not need a higher number: the full prompt stays under 12,000 + 2,000 characters.
- In the gap prompt the case, the question and the answer stand in one block, and the text is added after the fixed words, so the `{{` and `}}` of the old `format` call became single braces. The prompt the AI gets has the same words (G45-6).
- In the tagger prompt the code fence stays around the block. G45-6 wants every other line to stay.
- Tests of the callers: 14 files with 144 passed and 2 failed (the fingerprint and the separator lines above); after the change 15 files with 340 passed, and 24 more files with 391 passed.
- `ruff check .`: all checks passed. Smoke check: "Smoke check passed."

**Step 6, full run 1 (28 Dec, laptop, commit 4a28d60).** GitHub runs the same commit: push run 52216264753 success.

| Batch | Passed | Failed | Skipped |
|---|---|---|---|
| 1. `tests/ops` | 774 | 0 | 0 |
| 2. `test_da_a*` | 931 | 0 | 1 |
| 3. `test_da_[b-f]*` | 1070 | 0 | 0 |
| 4. `test_da_[g-q]*`, in parts | 3456 | 0 | 71 |
| 5. `test_da_[r-z]*` (1730) and the eight `test_db_*` files (120) | 1850 | 0 | 0 |
| Total | 8081 | 0 | 72 |

Batch 4 passed the time limit of 30 minutes and was stopped inside `test_da_g42_run.py`. Up to that file it had 2641 passed and 71 skipped, counted from its output. The rest ran in two more commands: 809 passed (from `test_da_g42_run.py` on) and 6 passed (`test_da_g_review_fixes.py`). Together that is the 3527 tests that batch 4 collects. Batch 5 took 32 minutes and finished. Its patterns `test_[!d]*`, `test_d[!a]*` and `test_da[!_]*` were refused by pytest, so the eight `test_db_*` files, the only files they match, were named one by one. The skipped tests are 70 in `test_da_g39_*`, which need Linux, and one each in `test_da_g30_demo.py` and `test_da_arch_denylist.py`, which need a file that is not on this laptop.

`git diff --stat origin/main...HEAD`: only `src/agents/`, `src/data/*prompt*.md`, `tests/`, `specs/` and `CLAUDE.md` (spec section 8).

**Code review round 1 (28 Dec, 833c972):** PASS, 0 Must fix, 1 Should fix, 3 FYI.
- **Should fix, done:** for an Enhance target, the order "the only code you may change" stood only inside the `current_text` block. `SCOPE_ORDER` (`da_enhance_build_checks.py`) now repeats it in our own words directly after the end line: "Change only the functions listed above under "Functions in scope". Do not change the other code of this file." The build loop sends it with the marker `{{developer_lines}}`, before the sentence about his own lines. It is a new sentence next to the two repair sentences, for the same reason, and is named in the PR text.
  - Callers: `build_code_prompt` is called at `da_build_loop.py:1085` (changed) and in the tests of the table above (no change: the argument is the same). `scoped_view` and `scope_problems` did not change.
  - Red first: `pytest tests/test_da_g42_build.py -k g45`: 1 failed, 1 passed. `test_g45_the_order_about_the_scope_stands_outside_the_block[10-1]`: `assert 0 == 1`. After the fix both pass. The test builds the real Enhance form of the prompt (request 10), which also answers the FYI that the helper never uses `scoped_view`.
- **FYI, no change:** the `enhance` section of the approach prompt holds two such orders. The spec lists that section as inside, and plain code checks the plan (`_target_problems`).
- **FYI, no change:** in the test plan and record revision prompts, the exceptions of a record stand only inside the record block. These prompts hold no rules, so there is nothing an exception could change. Remember it when rules are ever added there.

**For review round 2.** Full run 1 is from commit 4a28d60 (8081 passed, 0 failed, 72 skipped). For the fix: 10 test files of the build prompt, Enhance, Refine picks and G45: 317 passed. `ruff check .`: all checks passed. Smoke check: "Smoke check passed." The GitHub run of the pushed fix is still running; it must be green before the PR. Source changed, so full run 2 follows after the review.

**Code review round 2 (28 Dec, 8bdca49):** PASS, 0 Must fix, 0 Should fix, 1 FYI (a line number in this plan, corrected). The review is closed.

**Full run 2 (28 Dec, laptop, commit 8bdca49).** GitHub runs the same commit: push run 52229526397 success. The large batches were split so that each stays under the time limit.

| Batch | Passed | Failed | Skipped |
|---|---|---|---|
| `tests/ops` and the eight `test_db_*` files | 894 | 0 | 0 |
| `test_da_a*` | 931 | 0 | 1 |
| `test_da_[b-f]*` | 1070 | 0 | 0 |
| `test_da_g[1-2]*` | 827 | 0 | 0 |
| `test_da_g3*` | 965 | 0 | 71 |
| `test_da_g[4-9]*`, `test_da_g[_a-z]*`, `test_da_[h-q]*` | 1666 | 0 | 0 |
| `test_da_[r-s]*` | 1109 | 0 | 0 |
| `test_da_[t-z]*` | 621 | 0 | 0 |
| Total | 8083 | 0 | 72 |

That is run 1 plus the two new cases of round 1. The skipped tests are the same ones. Nothing in `src/` or `tests/` changed after this run.

