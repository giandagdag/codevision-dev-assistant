# Fix G49 plan: at most 5 gap questions for one request

Spec: `specs/fix-g-49.md` (v1.0, approved 28 Dec 2026). Branch `phase-g-fix-49`, cut from `origin/main` at a700bed (the merge of G48, PR #246).
Commit subjects "G49 step N". The PR goes into `main`; the chief merges. No new library, no change in `ops/` or `.claude/`.

## Checks at branch start

**Green before the start (Z1).** The last merged PR is #246 (`phase-g-fix-48`). `ops/ci_failures.py phase-g-fix-48` at e3dd833: pull_request run 52342551743 success, push run 52342529506 success, no failure lines. No laptop baseline is needed.

**Section 3 of the spec against the code.** Every listed item exists: the question card and its options in `da_question_popup.py`, the line "The criteria list is full, so I did not ask about" is `GAPS_LEFT_OUT` in `da_understand_flow.py:213`, and the test set number is drawn at `da_admin_scorecard_tab.py:231` and `:489`. No screen file changes.

## Design

**Part A.** The session gets two new fields, both with an empty default:
- `named_gaps: list[str]`: the cases a chat line has named (A5).
- `helped_gaps: list[Gap]`: the gaps that wait for the senior (A4). The spec names only the first field. The second one is needed because the "I need help" answer is deleted when the answers are applied, so the next check cannot know which gap waits.

| Piece | How |
|---|---|
| Helper `same_case(case, known)` in `da_rule_conflicts.py` | The comparison of `keep_real_gaps` (60% of the words of the known case), taken out of it so that the chat line uses the same one. One way only: other answered cases never drop the app's own limit question (without this, "a number over the limit" would drop it, A3), but an answered limit question still drops an AI gap that rewords it, as today |
| `keep_real_gaps` | The limit question takes none of the 5 places |
| `remember_gap(session, case, helped)` in `da_understand_rules.py` | The one place that writes `answered_gaps` and `helped_gaps`. An answer adds the case once and ends the wait. "I need help" (also after an earlier answer, by Back) takes the case out of the answered ones and keeps the gap. Used by `save_answer`, `_rule_button` and `gap_not_needed` |
| `_check_rules` | Puts the waiting gaps before the gaps of the AI, also when the AI does not find them again. Nothing but his own answer ends the wait: `keep_real_gaps` is not used on them, because an answer to "empty file name" would then drop "empty file" by its words, also through the new criterion or the "Not needed" line. A gap of the AI that only rewords a waiting one is not asked twice |
| `_gaps_to_ask` | The limit question, then the waiting gaps, then the first new gaps that still have a place: 5 minus the answered ones (without the limit) minus the waiting ones. With a full list also at most 2 in the one round. The rest goes into one chat line |

**The limit question on "I need help"** is not kept in `helped_gaps`: plain code finds it again at every check, and it is never left out.

**A full list (A7).** The G36 line comes where it comes today: after the round, not during it, because the check after the round finds the same gaps again. One new situation: the list is full, the round is not done, and no place is left of the 5. Then nothing is asked, no later check follows, and the G36 line comes at once.

**Once named, never again (A5)** goes for both lines: a case that one of them named is not named again by either. Today the G36 line repeats a case at every check. The spec keeps that line and its moment, and says in A5 and G49-6 that a case is named once. No existing test depends on a repeat.

**The Refine check stays.** `keep_real_gaps` can now give 6 gaps (the limit question and 5). `check_record` cuts `result.gaps` to `GAP_LIMIT` at line 497, before `keep_changed_gaps` filters them, which gives exactly the gaps of today.

**Part B.** `build_prompt` and `fill_template` get the value `asked_before`: each answered case on one line (`one_line`), or "(none)". The waiting gaps are not in it, because nobody decided them. The block has its own small heading after the request.

**Part C.** Only `da_scorecard_requests.json`.

## Callers

| Changed piece | Used at | Needs a change |
|---|---|---|
| `keep_real_gaps` | `da_rule_check_agent.py:97`; tests `test_da_g13_covered_gaps.py`, `test_da_g24_checks.py:133`, `test_da_g36_not_needed.py:49`, `test_da_rule_conflicts.py:202,213`, `test_da_understand_gaps.py:167,192` | no: the same arguments; the only new answer is the sixth gap when the limit question is there |
| `run_rule_check` | `da_understand_flow.py:1036`, `da_refine_lanes.py:494`; tests `test_da_g13_logic.py:42`, `test_da_g13_notes.py:36`, `test_da_g23_logic_limits.py:99,135`, `test_da_g40_cut_json.py:164`, `test_da_question_popup.py:127`, `test_da_rule_check_agent.py` | `da_refine_lanes.py:494` yes (cut to 5, step 1). The others no: same arguments |
| `build_prompt` of the rule check | `da_rule_check_agent.py:73`; tests `test_da_g13_logic.py:54`, `da_g45_prompts.py:373` | line 73 and `da_g45_prompts.py` yes, step 2. The new argument has an empty default |
| `_check_rules` | `da_understand_flow.py:714,1159,1252`, `da_understand_answers.py:292` | 1252 yes: the button's gap is answered before the check. The others no: they pass the saved session, in which `save_answer` already wrote the answer or the help |
| `_store_rule_check`, `_gaps_to_ask` | `da_understand_flow.py:720,1169,1267,1066`, `da_understand_answers.py:355` | no |
| `save_answer` | `da_understand_answers.py:185,193`; `test_da_question_popup.py:92,93,102,112` | no. Refine does not use it (`da_refine_questions.py` answers on its own state) |
| `gap_not_needed` | `da_developer_assistant_page_callbacks.py:966`; tests `test_da_g36_not_needed.py:85`, `test_da_g36_rounds.py:109`, `test_da_g40_customer_data.py:220`, `test_da_understand_gaps.py:97,99` | no |
| `UnderstandSession` (saved shape) | made at `da_enhance_flow.py:405`, `da_understand_flow.py:350`; read by `db_tbl_da_understand.py` | no: empty defaults. An old session has no waiting gaps: a gap on which he asked for help before G49 is an open gap until the next check, as section 4 says |
| `APP_VERSION` | `da_scorecard_job.py`, `test_da_g41_set.py:215`, `test_da_g41_job.py:87` | no: they read the constant |
| the scorecard set | `da_scorecard_set.py:20`; tests `test_da_g41_set.py:36`, `test_da_g41_job.py:87` | the two tests yes, step 3 |

## Tests

`tests/test_da_g49_gap_limit.py`, with the helpers of `tests/da_full_list.py` (a request at the question card, with a chosen number of criteria) and scripted rule checks. No AI is called.

| Test | How |
|---|---|
| G49-1 | An AI with 3 new gaps at every check, each answered with Add: 5 different ones asked, the line names the others, Proceed confirms, and no left-out case is in the record |
| G49-2 | 3 answered cases on the session, a check that finds 5: the first 2 are open, the line names the other 3 |
| G49-3 | 5 answered cases. A conflict is open. A sentence with "minimum" gives the limit question, with room and with a full list, and with an answered case "a number over the limit". After an answer and after "Not needed" it does not come back. Five AI gaps and the limit question are 6 open gaps with no answers yet. Safety: a new request with a harmful text is stopped before any rule check, so nothing of this fix is reached; the existing tests of the safety check (`test_da_safety_*`, `test_da_g5_*`) prove it, and the plain limit code never sees it |
| G49-4 | Add, own answer, Not needed on the card with room; Replace, Merge and Not needed with a full list; the older Add and Not needed buttons: `answered_gaps` holds the case once. Back and another answer: still once |
| G49-5 | 4 answered and help on the fifth: the check finds only new gaps, and the open gap is the one that waits. Also after a check that could not run and Try again. Reworded by the AI: asked once. Add, Back and then help: not counted |
| G49-6 | Two checks leave out one case, the second in other words: one line. Also over the two kinds of lines |
| G49-7 | Full list with 4 answered: 1 asked, no line; after it the G36 line only. Full list with 5 answered: nothing asked, the G36 line at once |
| G49-8 | The block in the prompt, "(none)" without cases and from Refine, the B2 text once, the limit sentence word for word |
| G49-9 | A session without the new fields, with 5 answered and 2 open cards: the cards are still there, it loads and finishes |
| G49-10 | Each question of the spec with its answer |
| G49-11 | The scorecard with `NewGapEachTime`: agreed, 5 gap questions |
| Refine | A version 2 check with the limit question and 5 gaps of the AI keeps the 5 of today |

**Red first.** The tests of a step are run before its code, and the result goes under Results.

**Existing tests that change on purpose:** the list in section 5 of the spec. `test_t3_the_limit_of_twelve_answers` changes in step 1 and not in step 3, together with G49-11, because Part A changes its result. Its new AI finds a new conflict at each check.

## Touch list (Z3)

| Step | Files |
|---|---|
| 1 | this plan, `CLAUDE.md`, `src/agents/da_app_version.py`, `src/pydantic_classes/da_rule_conflict_models.py`, `src/pydantic_classes/da_request_record_models.py`, `src/agents/da_rule_conflicts.py`, `src/agents/da_understand_rules.py`, `src/agents/da_question_popup.py`, `src/agents/da_understand_flow.py`, `src/agents/da_refine_lanes.py`, `tests/test_da_g49_gap_limit.py` (new), `tests/test_da_g41_person.py` |
| 2 | this plan, `src/data/da_rule_check_prompt.md`, `src/agents/da_rule_check_agent.py`, `tests/da_g45_prompts.py`, `tests/data/da_g45_before.json` (only the entry `rule_check`), `tests/test_da_g49_gap_limit.py` |
| 3 | this plan, `src/data/da_scorecard_requests.json`, `tests/test_da_g41_set.py`, `tests/test_da_g41_job.py`, `tests/test_da_g49_gap_limit.py` |
| Close-out | this plan, findings of the review |

**Not in any commit:** `docs/*.png` that browser tests rewrite, `ops/work_queue.json`, the stray `specs/parked-items.md.add`.

## Steps

1. **Current phase and Part A.** The Current phase lines of `CLAUDE.md` (G49 in progress, G48 PR #246 and G47 PR #244 merged) and `APP_VERSION` "G49" go here and not in a step 4, as in G47 and G48: the house rules want Current phase first, and `test_da_g41_set.py` wants the two to agree. Proof: G49-1 to 7, 9, 11, the Refine test, and the test files of the callers: `test_da_understand*.py`, `test_da_question_popup*.py`, `test_da_rule_c*.py`, `test_da_g9_*`, `test_da_g12_*`, `test_da_g13_*`, `test_da_g16_*`, `test_da_g23_*`, `test_da_g24_*`, `test_da_g36_*`, `test_da_g40_customer_data.py`, `test_da_g41_*`, `tests/ops/test_ops_status.py`.
2. **Part B.** Proof: G49-8, `test_da_g45_*`, `test_da_rule_check*.py`, `test_da_g13_logic.py`, `test_da_g23_*`, `test_da_g24_checks.py`, `test_da_g40_cut_json.py`, `test_da_g41_*`.
3. **Part C.** Proof: G49-10, `test_da_g41_*`, `test_da_g42_*`.

After each step: its tests, `ruff check .`, the smoke check, commit, push.

Close-out, no build step: the 5 test batches (run 1), ruff, smoke check, green GitHub run, `git diff --stat origin/main...HEAD`, code review (max 3 rounds, with the question of Z5), run 2 if source or tests changed, the PR with the honest limits of spec section 8.

## Seen, not changed

`value_covered` (G13 P7-3) also looks at the limit question: its words "limit" and "number" count as a gap about a big number, so a criterion with a number of 100 or more in its Given drops the question. That is so today, and the spec does not name it.

The plan review says that A3 ("never left out") does touch this. It goes into the PR as a known gap, and Gian can ask for it. No spec line asks to change `value_covered`.

## Results

**Plan review round 1 (29 Dec):** APPROVE, 0 Must fix, 3 Should fix, 5 FYI. The three Should fix are in the design above: the one-way rule of `same_case`, no answered cases in the check of the waiting gaps, and the place of the cut in Refine. Each gets a test: an answered limit question drops a reworded AI gap (G49-3), two similar gaps in one round of which one waits (G49-5), and a version 2 check with a confirmed version (Refine). The PR also says that a question on "I need help" now blocks Confirm until it is answered or covered, and that a check at Proceed confirms in the same click when it only leaves cases out. `test_da_f1_decision_popup.py` and `test_da_g25_retry.py` join the test files of step 1.

**Step 1 (29 Dec, laptop).**
- Red first, the new tests before the code: **23 failed, 21 passed** (`test_da_g49_gap_limit.py` and `test_da_g41_person.py`). G49-1: 4 more gaps than 5 were asked. G49-2: 5 open in place of 2. G49-3: the open gap "alpha" with 5 answered; the limit question was dropped for "a number over the limit", and as one of the 5 places it pushed out "echo". G49-4: the older buttons wrote nothing. G49-5: only the new gaps were open. G49-11: "Too many questions." Some of the 23 failed because the field `named_gaps` was not there yet. Passed from the start, because they prove that something stays the same: the answers on the card (G49-4), an answered limit question in words of the AI, the version 2 check, and the other tests of the pretend developer with the new proof of 12 answers.
- One change to the design while building: a waiting gap is never dropped by plain code (see the table). The plan said that a covered one would go away, but the criterion of a similar gap covers it too.
- After the code: the two files, 44 passed. The test files of the callers: 519 and 677 passed. No other existing test changed.
- `ruff check .`: all checks passed. Smoke check: "Smoke check passed."

**Step 2 (29 Dec, laptop).**
- Red first, the three tests of G49-8 before the code: **3 failed** (`IndexError`: the block `asked_before` is not in the prompt).
- After the code, `test_g45_6` failed for `rule_check` only, as the spec expects ("At index 61 diff: '## Asked before ...' != '## How to reply'"). Then the entry `rule_check` of `da_g45_before.json` was saved again; the other 29 entries did not change.
- The new file, the G45 tests and the test files of the callers: 455 passed. `ruff check .`: all checks passed. Smoke check: "Smoke check passed."

**Step 3 (29 Dec, laptop).**
- Red first, G49-10 and the set number before the change of the set: **23 failed, 7 passed**. The 7 are answers that stay the same, for example "Which sections should it have?" for number 3.
- After the change: the scorecard tests of G41, G48 and G49, 397 passed. `test_da_g42_*` without its browser file: 144 passed. `ruff check .`: all checks passed. Smoke check: "Smoke check passed."
- **WAITING #247.** `test_da_g41_browser.py` and `test_da_g42_browser.py` fail, 2 tests each: "expected to contain text 'About the same'", but the page says "Not compared ... The test set has changed (set 1 then, set 2 now)". The page is right and does what Part C wants. The tests save an earlier run of set 1 (`test_da_g41_browser.py:44`, `test_da_g42_browser.py:49`). Both files are not in the list of section 5, which says "and no others", so they are not changed without Gian's answer. Recommended: the set number 2 for the earlier run, one word in each file. The plan and the trial in the cloud did not see it: these tests need a real browser. GitHub does run them.

**Full run 1 (29 Dec, laptop, commit ad27f06).** The batches are split as in G48.

| Batch | Passed | Failed | Skipped |
|---|---|---|---|
| `tests/ops` | 774 | 0 | 0 |
| `test_da_a*` | 931 | 0 | 1 |
| `test_da_[b-f]*` | 1070 | 0 | 0 |
| `test_da_g[1-2]*` | 826 | 1 | 0 |
| `test_da_g3*` | 965 | 0 | 71 |
| `test_da_g[4-9]*`, `test_da_g[_a-z]*`, `test_da_[h-q]*` | 1784 | the 4 of #247 | 0 |
| `test_da_[r-s]*` | 1109 | 0 | 0 |
| `test_da_[t-z]*` | 621 | 0 | 0 |
| `test_db*` | 120 | 0 | 0 |

- The one failure in `g[1-2]` is `test_da_g13_installed_packages.py::test_real_python_lists_itself`: "Could not read the installed packages." It starts a real Python and gives it a few seconds, and the laptop was busy. By itself it passes (7 passed), as it did in step 1 and on GitHub. This fix does not touch it.
- The output of the batch `g[4-9]` was cut in the middle, so its counts were not seen. It was run again in two parts, with the same source and tests (commit 959529c): `test_da_g4*` collected 1243, and its progress lines up to 100% show 1239 passed and the 4 failures of #247; the rest, 545 passed.
- GitHub at ad27f06 (push run 52361763336, the whole suite): red, with exactly the 4 failures of #247 and no other.

A run 2 is needed in any case, because the answer to #247 changes test files.

**Code review round 1 (29 Dec, 959529c):** FAIL, 1 Must fix, 1 Should fix, 3 FYI. No defect in the code. Z5: no change in behaviour that the spec does not name.
- Must fix, the missing counts of one batch: done, see the table.
- Should fix, `value_covered` can drop the limit question (A3): asked as point 2 of #247, written down as G49-a in `specs/parked-items.md` (not on the touch list; the house rules keep deferrals there), and it goes into the PR as a known gap. Nothing waits on it.
- FYI for the PR: more than 5 gaps in one check are cut without a name (also G49-a); a check at Proceed can name cases and confirm in the same click; a question on "I need help" stays open until he answers its card, also when a typed correction covers it.

**Answer to #247 (Gian, 29 Dec): Option A on both.** The item is no longer waiting.
- The earlier run that `test_da_g41_browser.py` and `test_da_g42_browser.py` save has set number 2. Nothing in the app changes. Both files are added to the list in section 5 of the spec. Red first: the 4 failures of push run 52389275632 at 9d23fc3 ("Not compared", expected "About the same"). After the change: 4 passed on the laptop. `ruff check .`: all checks passed. Smoke check: "Smoke check passed."
- G49-a stays a known gap. The Refine code is unchanged, and the PR body names the gap.

**Code review round 2 (29 Dec, c6865c1):** PASS, 0 Must fix, 0 Should fix, 3 FYI. Two FYI are done in text: G49-a in the parked items names Gian's choice, and section 8 of the spec names the gap. The third stays: the two browser tests hold the set number 2 as a fixed number, so they need a change again when the set gets number 3.

**Full run 2 (29 Dec, laptop, commit c6865c1).** Nothing in `src/` or `tests/` changed after it.

| Batch | Passed | Failed | Skipped |
|---|---|---|---|
| `tests/ops` | 774 | 0 | 0 |
| `test_da_a*` | 931 | 0 | 1 |
| `test_da_[b-f]*` | 1070 | 0 | 0 |
| `test_da_g[1-2]*` | 827 | 0 | 0 |
| `test_da_g3*` | 965 | 0 | 71 |
| `test_da_g4*` | 1243 | 0 | 0 |
| `test_da_g[5-9]*`, `test_da_g[_a-z]*`, `test_da_[h-q]*` | 545 | 0 | 0 |
| `test_da_[r-s]*` | 1109 | 0 | 0 |
| `test_da_[t-z]*` | 621 | 0 | 0 |
| `test_db*` | 120 | 0 | 0 |
| **Total** | **8205** | **0** | **72** |

Three batches (`[b-f]`, `g[1-2]`, `[r-s]`) went over the time limit of one command and ended in the background, partly at the same time as the next batches. Their counts come from their own finished output.

GitHub at c6865c1: push run 52433058002, success.

**What is left:** the PR, and its GitHub run.
