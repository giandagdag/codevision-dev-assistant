# Fix G36 plan: room for 20 criteria, and gap cards that work when the list is full

Spec: `specs/fix-g-36.md` (v1.1). Branch `phase-g-fix-36`, cut from `origin/main` at 4ba8c88 (G35 is merged,
PR #218). PR goes into `main`. Seven steps, commit subjects "G36 step N". A builder run does at most three
steps. Z1 to Z5 of G13 Part 0 apply.

## Checks at branch start

**Z1, green before the start.** The source and tests of this branch are the same as at 36cb435, where G35 ran
its final batches (`git diff --stat 36cb435 HEAD` shows only the G35 plan and this spec). Those counts are
the baseline: 6174 passed, 2 skipped, 2 xpassed, 0 failed, ruff clean, smoke check passed. Per batch: ops 735;
`a*` 928 (1 skipped); `[b-f]*` 1068 (2 xpassed); `[g-q]*` 1595 (1 skipped); `[r-s]*` 1107; `[t-z]*` 621;
`test_d[!a]*` 120. The G12 safety net is `test_da_safety_net_*.py`, in the `[r-s]` batch.

**Panel check against the code.** Every "stays" and "changes" item of the three lists exists:
- Question card (`da_question_popup_layout.py`): question text, suggested wording line, options, one text box,
  red line `da-question-error`, Back, Next / Finish, and also "Answer later" (not listed, so it stays).
  Options come from `da_question_popup.py:247` (`_gap_question`) and `:93` (I need help).
- Summary: Decisions list, chat. Refine: the same card, one question at a time (`da_refine_questions.py`).
Nothing listed is missing.

**Z2, what already pins today's behaviour.** `test_da_understand_answers.py`, `test_da_understand_gaps.py`,
`test_da_g13_own_gap.py`, `test_da_g13_popup_keys.py`, `test_da_g13_popup_matrix.py`,
`test_da_g13_logic.py`, `test_da_g23_logic_limits.py`, `test_da_g24_card.py`,
`test_da_rule_check_versions.py`, `test_da_question_popup_layout.py`, `test_da_g16_card_browser.py`. None is
edited. Only tests that name the number 12, and one prompt hash, change (step 1, spec A3 and A4).

## Choices this plan makes where the spec leaves room

1. **Chat line.** Today's lines read "Gap 1: <case> → Add: ...". The new ones keep that form:
   "Gap 1: <case> → Replaced AC-3: ..." and "Gap 1: <case> → Merged into AC-3: ...".
2. **Kind.** A replaced criterion becomes a failure case, as every added gap criterion does today; C6 needs
   this. A merged one keeps the kind of the picked criterion.
3. **A "Not needed" decision is not checked as request text.** `texts_of` feeds the rule check, the design
   advice and the fingerprint. An out-of-scope line is not in it, so the decision that takes its place is
   left out too. Otherwise a reason such as "passwords are out of scope" would block Confirm, a reason with
   the word "limit" would start a new gap, and the changed fingerprint would hide the gaps still open on
   the older button path. The decision keeps its place in the list, so DD numbers do not move.
4. **The decision's question is "Gap: <case>: <question>"**, cut at 300. The case must be in it, because
   `keep_real_gaps` looks for the case. The word "Gap: " in front marks it: the developer types only a choice,
   never a question, so an own answer "Not needed: ..." on a normal decision is still checked as before.
5. **A round (D2) counts as done** when the check found the list full, and every gap card of that check was
   answered. A re-check while they are still open, or after "I need help", asks them again.
6. **A criterion with a senior's approved exception (RX-n)** is not offered in the dropdown: Gian chose option A on
   #219 (23 Dec 07:02). The approval is stored by ID (`da_understand_rules.py:77-94`), so it would otherwise
   silently count for the new text.
7. **Limit-value gap on a full list:** the same choices as the others, plus "My own answer" (C1 read as written).

## Touch list (Z3)

| Step | Files |
|---|---|
| 1 | `CLAUDE.md`, `README.md`, `src/pydantic_classes/da_request_record_models.py`, `src/data/da_understand_prompt.md`, `src/agents/da_understand_agent.py`, `src/data/da_test_plan_prompt.md`, `src/agents/da_refine_checks.py` (comment), `tests/test_da_refine_checks.py`, `tests/test_da_request_record_models.py`, `tests/test_da_understand_checks.py`, `tests/test_da_g30_characterisation.py`, new `tests/test_da_g36_limits.py` |
| 2 | `da_understand_rules.py`, `da_understand_answers.py`, `da_understand_flow.py`, `da_gap_answer.py`, `da_request_record_models.py`, `da_developer_assistant_page_callbacks.py`, new `tests/test_da_g36_cards.py` |
| 3 | `da_understand_rules.py`, `da_understand_answers.py`, `da_understand_flow.py`, `da_refine_rules.py`, `da_rule_conflicts.py`, `da_approach_checks.py`, `da_request_record_models.py`, new `tests/test_da_g36_not_needed.py` |
| 4 | `da_question_popup.py`, `da_understand_answers.py`, `da_understand_rules.py`, `da_request_record_models.py`, new `tests/test_da_g36_full_list.py` |
| 5 | new `src/agents/da_merge_criteria.py`, new `src/data/da_merge_criteria_prompt.md`, `da_understand_fake_script.json`, new `tests/test_da_g36_merge.py` |
| 6 | `da_question_popup_layout.py`, `da_question_popup_callbacks.py`, `da_developer_assistant_page_callbacks.py`, `da_styles.py` if needed, new `tests/test_da_g36_card_screen.py`, new `tests/test_da_g36_browser.py` |
| 7 | `da_understand_flow.py`, `da_understand_answers.py`, `da_request_record_models.py`, `specs/parked-items.md`, new `tests/test_da_g36_rounds.py`, new `docs/g36-*.png` |

This plan changes in every step. **Not in any commit:** `docs/g16-card-*.png` (a browser test rewrites them),
`ops/work_queue.json` and the stray `specs/parked-items.md.add`.

## Steps

### Step 1. Part A: the limit is 20
1. `CLAUDE.md` Current phase: G36 in progress; G35 (PR #218) and G34 (PR #217) as the merged ones; G32 goes.
2. `LIST_LENGTH_LIMIT = 20` (A1).
3. `da_understand_prompt.md` lines 65 and 82 get the marker `{{list_limit}}`; `build_prompt` fills it (A2).
4. The three tests use the constant; the comment in `_criteria_problems` and the README line follow (A3).
5. The test-plan prompt gets the A4 sentence. `PLAN_PROMPT_SHA256` in `test_da_g30_characterisation.py` is
   updated: spec A4 changes exactly this text.

Callers of the constant: `da_refine_checks.py:193`, `da_understand_checks.py:299`, `da_understand_rules.py:189`,
`da_understand_answers.py:442`, `da_understand_flow.py:1893`, `da_refine_rules.py:162`, models `:24, :119, :159`.
All read the constant, no change. Callers of the Understand `build_prompt`: `da_understand_agent.py:151`,
`test_da_rule_check_agent.py:63`, `test_da_understand_agent.py:41, :53, :60`, `test_da_fake_onprem_server.py:95`: no
change (same arguments).

Tests: T1 (20 of each load, 21 refused, the prompt shows the constant), G36-1. Red first: 20 fail to load.

### Step 2. Part B: the right message on the right card
1. `FULL_LIST_MESSAGE` in `da_understand_rules.py` (B1). `with_gap_criterion` raises it for a full list and
   `NO_CRITERION_MESSAGE` for bad text. Bad text includes a part that is empty or longer than 300: today that
   gives a raw Pydantic error text. A new `criterion_parts(text)` returns the three parts or None.
2. `_build` gets `trial=True` for the test build (B2, B3). It runs at every Next on the answers up to the
   current card, package questions left out as today. In a trial, an own answer in plain words adds a
   stand-in criterion, so it takes one place. An earlier card with no answer yet is skipped in a trial that is
   not the last card; on the last card it is refused as today.
3. B4: a card that does not fit raises `CardProblem` (a kind of `UnderstandError`) with its position. When it is
   the current card: the message shows there and nothing is saved. When it is an earlier card: the current
   answer is saved, `popup_index` goes to that card and the message is kept in the new session field
   `popup_error` (default ""). `_with_popup` draws it with the `error` argument `question_modal` already has.
   The next Next, Back or new round clears it.
4. "Finish never refuses": `plain_gap_answer` treats an AI criterion with an empty or too long part as
   unreadable, so the answer is kept as a Not needed reason, as for any unreadable reply today. (`Not needed`
   itself can still find a full list until step 3.)

Callers of `with_gap_criterion`: `da_understand_answers.py:452`, `da_understand_flow.py:1196`,
`da_refine_rules.py:117, :157`. All show the `ValueError` text, so all get the right message with no change.
Callers of `popup_next`: `da_question_popup_callbacks.py:191`, and `test_da_f1_decision_popup.py`,
`test_da_g13_advice_popup.py`, `test_da_g13_help.py`, `test_da_g13_own_gap.py`, `test_da_g13_popup_keys.py`,
`test_da_g13_popup_matrix.py`, `test_da_g13_package_question.py`, `test_da_g16_inbox.py`, `test_da_g16_pinned.py`,
`test_da_g25_retry.py`, `test_da_g25_switch.py`, `test_da_understand_answers.py`: no change (same arguments). The
test build now also runs at every Next, so all these files are run in this step; an answer that fits today still fits.
Callers of `_build`: `da_understand_answers.py:122, :191`, both changed here. Callers of `_with_popup`: page callbacks
`:687, :743`, `test_da_f1_decision_popup.py:83, :152, :166`, `test_da_question_popup.py:144`,
`test_da_understand_answers.py:192`: no change (same arguments). `plain_gap_answer`: `da_understand_answers.py:290`, no change.

Tests: T4, T5, T6 (first half), a too long own criterion, an old session with an earlier answer that does not
fit. Red first: T4 (both texts are the same today, and only on the last card).

### Step 3. Part E: "Not needed" always works
1. `NOT_NEEDED_LINE` moves to the models file, and `Decision` gets a read-only `gap_not_needed` property (the
   question starts with "Gap: " and the choice with "Not needed: "). It is not saved, so the record shape does not change.
2. `rules.with_not_needed(record, gap, reason, now)` returns the new record and the changed field name: an
   out-of-scope line with room, else a decision (E1). All three places call it (E2): `_apply_gap`,
   `gap_not_needed`, `perform_rule_button`. `NO_ROOM_MESSAGE` goes.
3. `texts_of` and `decision_clashes` skip these decisions (choice 3 above). `value_covered` reads them next to
   the out-of-scope lines, so a reworded big-number gap is not asked again.

Callers of `texts_of`: `da_advisor_agent.py:52`, `da_advisor_rules.py:114, :182`, `da_advisor_checks.py:50`,
`da_understand_advice.py:106, :107`, `da_refine_scope.py:41`, `da_rule_check_agent.py:55`, and
`da_rule_conflicts.py:85, :197, :312, :362, :417, :527`. They get exactly today's text for every record without a "Not needed" decision, so none changes.
Callers of `_apply_gap`: `da_understand_answers.py:400` (passes the time) and `test_da_g23_logic_limits.py:148, :153`
(the new argument has a default).
Callers of `gap_not_needed`: page callbacks `:964`, `test_da_understand_gaps.py:97, :99`. Of `perform_rule_button`:
`da_refine_actions.py:524`, `da_refine_questions.py:85`, `test_da_rule_check_versions.py:142`. Of `decision_clashes`:
`da_approach_checks.py:432`, `da_approach_flow.py:685`; through `decision_conflicts`: `da_approach_flow.py:1119, :1536`,
`test_da_g23_approach_decisions.py:46, :57, :67, :75, :76`, `test_da_g28_baseline.py:53`. Of `value_covered`:
`da_rule_conflicts.py:505`. None changes: same arguments, and the same result while the list has room.

Tests: T10 in all three places, the fingerprint stays the same, a reason that names an out-of-scope item does not
block Confirm, and an own answer "Not needed: ..." on a normal decision is still checked. Red first: T10.

### Step 4. Part C, the full-list card and both answers (no AI yet)
1. `QuestionAnswer.criterion: str = ""` (C8). `popup_next(..., pick="")` and `save_answer(..., pick="")`.
2. `card_questions(session)` in `da_understand_answers.py`: `popup_questions` plus, for each gap card, the
   record as it is after the earlier saved answers (the same walk as the trial build). When it is full, the
   card gets the options Replace a criterion, Merge with a criterion, Not needed (and My own answer for the
   limit-value gap), the line "The list is full (20 of 20)." and `picks`: the criteria no earlier card added,
   replaced or merged (C1, C5). No option is recommended. `_require_questions` uses it.
3. `_apply_gap` for the two options: the pick must be in the list; text checks in one function
   `criterion_text_problem(...)`: the three parts, one clear result, not vague, not a repeat of another or of the
   picked criterion (C4). C6 for Replace. Same ID. In the final build (after the plain-words calls) a repeat
   gives "AC-n already covers this" instead of a refusal, because Finish may not refuse.
4. `_apply_answers`: the picked IDs leave `replaced_results` (C7) and also `auto_rewords`, else "Undo reword
   AC-n" would put the old "then" into the new criterion. One audit line each, `criterion_replaced` or
   `criterion_merged`, with the ID and the gap number only.
5. `picks` leaves out a criterion with an RX-n line (choice 6, #219 option A).

Callers of `popup_next`: as in step 2, the new argument has a default. `save_answer`: `da_understand_answers.py:117, :124`
(changed), `test_da_question_popup.py:92, :93, :102, :112` (default). `QuestionAnswer`: `da_question_popup.py:300`
(changed), `da_approach_questions.py:47`, `test_da_g13_popup_keys.py:81`, `test_da_g16_answer_later.py:164`,
`test_da_question_popup_layout.py:54` (default). `_require_questions`: `da_understand_answers.py:106, :142, :173, :189`,
no change (`:142` is the package card, which has no gaps). `_apply_gap`: as in step 3. `_build`: `:122, :191`
(changed). `_apply_answers`: `:133`, no change.

Tests: T2, T3 (both answers, with a typed text), T6 (second half), T7, T8, an undo after Replace, an RX-n criterion.

### Step 5. Part C, the merge call
1. `da_merge_criteria.propose_merge(settings, gap, criteria, pick="", client=None)`: one call with the Understand
   model (`get_understand_client`, step name `merge_criteria`), one retry with the reason (C3, C3a, C3b, C3c). It takes no database handle. Reply `{"criterion": "AC-n", "text": "..."}` or
   `{"no_match": true}`, read with `read_json_object`. Checks: known ID (the picked one when he picked),
   `criterion_text_problem`, every number (compared as a number) and quoted value of both kept. A failed call or
   two refusals give "failed" with the picked or first criterion's own text. The refused reply goes to the
   rejected-reply log. The fake script gets a `merge_criteria` entry.

Callers: none before step 6, the module is new. `get_understand_client` and `read_json_object` are used as they are.

Tests: T3a (engine side), a think block around the reply, the fake provider's scripted answer.

### Step 6. Part C, card
1. The card always draws, hidden until needed: the dropdown, the criterion box, the old-text line and the
   merge status line. It is a box of its own, not the reason box, so a suggested criterion can never be sent as
   a "Not needed" reason. Next also sends the pick and this box when the option is Replace or Merge.
2. Picking Merge, or another criterion while Merge is on, writes a numbered ask to a store. The server callback
   checks the owner, reads the card from the session, calls `propose_merge` and returns the reply with the same
   number and key. A browser callback fills the card only when number, key and option still match, so a late
   answer is ignored (T3b). Writing the AI's own pick into the dropdown is not a new ask.
3. "Merging..." shows and Next is off while the last ask has no reply **and Merge is the chosen option** (C3d). So if
   a reply never comes (connection lost), picking another answer turns Next on again. The existing rule for Next on
   Approach cards stays in the same callback. Any unexpected error returns the C3c message.
4. The merge does not take the request's AI lock: it saves nothing, and with the lock the second pick would be
   refused while the first call runs.
5. The draft store also keeps the pick and the criterion box. A card drawn again with a saved or drafted Merge
   text does not ask the AI again.
6. `_with_popup` and `box_for_option` use `card_questions`. Approach and Refine cards: nothing new is visible.

Callers of `question_modal`: page callbacks `:605` (changed), `:625, :647` (no change), `test_da_g13_popup_keys.py:65, :76,
:82`, `test_da_g13_popup_matrix.py:69`, `test_da_g13_popup_shape.py:38`, `test_da_g16_answer_later.py:24, :165`,
`test_da_g17_approach_card.py:86`, `test_da_question_popup_layout.py:34-77` (no change). Callers of `perform_popup` /
`handle_popup` / `_perform_popup`: `da_question_popup_callbacks.py:151, :160, :236` (changed),
`test_da_g17_approach_card.py:151, :168`, `test_da_g24_card.py:206, :229`, `test_da_g29_request_owner.py:62`,
`test_da_g13_package_question.py:168`, `test_da_g13_popup_keys.py:132` (new arguments have defaults). Callers of
`box_for_option`: `da_question_popup_callbacks.py:244`, `test_da_g17_approach_card.py:158, :160`,
`test_da_understand_answers.py:195, :197` (no change).

Tests: T3a (card side), T3b, T12 (browser at 1366 px), the owner check on the new callback, drafts, and switching
to another answer while the call runs.

### Step 7. Part D, then the finish
1. Session field `full_gap_round_done: bool = False`. `_store_rule_check`: room again: set it to False, gaps as normal (D3).
   Full and no round done: the first 2 gaps (D1). Full and done: no gaps, and the one chat line with the cases
   (D2). It is set in `_apply_answers` and `gap_not_needed` as choice 5 says.
   Callers of `_store_rule_check`: `da_understand_flow.py:682` (Proceed), `:1117` (Switch), `:1215` (old rule buttons),
   `da_understand_answers.py:247` (Finish). All four can meet a full list and get the rule from this one place, so none
   changes. Callers of `_apply_answers`: `da_understand_answers.py:133`. Of `gap_not_needed`: as in step 3. No change.
2. T9, T11 (a session and a record from before G36 load and finish), screenshots, parked items, full
   batches, ruff, smoke check, code review with the Z5 question, PR.

## Known limits and notes (for the PR body)
- One way only: a request saved with more than 12 items does not open in a version from before G36.
- Parked as G36-a (old problem, not made by G36): at Confirm, the "Proceed with these assumptions" cases
  become criteria without a check of the limit (`da_understand_flow.py:1556-1559`), so a list that is almost full can
  pass it. The same for `_apply_assumptions` and the assumptions list. The higher limit makes it rarer.

- Merge takes no request lock, so quick re-picks can run more than one AI call at the same time. The last pick wins.
- The chat line also names the case (choice 1).

## Results
- **Plan review round 1: 4 Must fix, 4 Should fix, 3 FYI.** All four Must fix were gaps in the caller lists. The one
  fix round completes them. Should fix taken: the "Gap: " mark (choice 4), Next never stuck (step 6), step 4 split
  into 4 and 5, and the senior approval question, asked as #219 (choice 6).
- **A review of the unchanged plan (builder's mistake, not a fix round).** The command that saved the fixes was refused
  by the safety hook while the reviewer was already started, so it read the old file and repeated round 1. It also
  named more callers of `build_prompt` and `question_modal`; these are added too.
- **Plan review of the fixed plan: APPROVED, 0 Must fix, 3 Should fix, 5 FYI.** All taken: the choice of a "Not needed"
  decision is cut at 300 too (step 3); a criterion for which an earlier card asks a senior is not in `picks` (step
  4); `_apply_one` changes with `_apply_gap`, its only caller is `da_understand_answers.py:323` (step 3); no Replace
  or Merge when `picks` is empty (step 4); a gap without a suggested criterion sends its case and question to Merge
  (step 5); the design advice sees these decisions where it reads the out-of-scope lines (step 3, adds
  `da_advisor_rules.py` and `da_advisor_agent.py` to the touch list); `_apply_answers` sets the round flag before it
  stores the check (step 7).
- **Step 1 red first** (`tests/test_da_g36_limits.py`, untouched source): 8 failed, 1 passed. Sample: `List should have at
  most 12 items after validation, not 20`. (The one that passed is the prompt test: it reads the constant, and
  prompt and constant still both said 12.) **Green after the change:** all 9 pass.
- **Step 1 checks:** the eight related test files, `tests/ops` and the `test_da_[g-q]*` batch (1604 passed, 1
  skipped) are green, ruff clean. The full batches are run at the end of each builder run, not after each step,
  because one full round takes hours; every step runs all test files that use what it changes.
- **Step 2 red first** (`tests/test_da_g36_cards.py`, with only the new message constant and the new session field
  added): 11 failed, 2 passed. Sample: `Failed: DID NOT RAISE UnderstandError` on card 1 of a full list. **Green after
  the change:** 13 passed. A card before the current one that no longer fits is opened at any Next, not only at
  Finish: it is the same check, so he sees it sooner. New shared helper `tests/da_full_list.py` (not in the touch
  list: steps 3 to 7 need the same request).
- **Step 2 checks:** all files named in the step's caller lists plus the g12, g13, g16, g17, g23, g24, g25,
  understand, rule and safety net tests: 802 passed. Ruff clean.
- **Step 3 red first** (`tests/test_da_g36_not_needed.py`, source of step 2): 8 failed, 2 passed. Sample: `The
  out-of-scope list is full. Please remove an item first.` in all three places. **Green after the change:** 10
  passed. Two more files than the touch list, as the plan review asked: `da_advisor_rules.py:174` and
  `da_advisor_agent.py:50` read the new `RequestRecord.left_out` (out-of-scope lines plus these decisions).
- **Step 3 checks:** advice, rule, understand, g23, g24, g25, g28, refine and g36 tests: 867 passed. Ruff clean.
- **Full batches on 8db6142 (steps 1 to 3, 23 Dec):** `tests/ops` 735 passed; `test_da_a*` 928 passed, 1 skipped;
  `test_da_[b-f]*` 1067 passed, 1 failed, 2 xpassed; `test_da_[g-q]*` 1627 passed, 1 skipped; `test_da_[r-s]*` 1107
  passed (the G12 safety net is here); `test_da_[t-z]*` 621 passed; `test_d[!a]*` 120 passed. Ruff clean, smoke
  check passed.
- **The one failure is not from G36:** `test_da_fake_onprem_server.py::test_wrong_key_gives_the_plain_401_message`. Its
  file passed when run again alone (23 passed), and no G36 step touches that code. Likely cause, from reading the
  code: the pretend server answers 401 before it reads the request body (`da_fake_onprem_server.py:216`), so Windows
  sometimes resets the connection and the client tries again. Not fixed here (surgical changes); to be parked
  as G36-b in step 7.
- **Step 4, how it was built where the plan left room.** `Question` got two fields, `full_list` and `picks`. The line
  "The list is full (20 of 20)." uses the existing small line under the question (`impact`). An old screen that still
  sends "Add the suggested criterion" on a full card gets the full-list message, not "Please choose one of the
  options". A criterion named by a design-advice answer on an earlier card is not in `picks` either: Switch writes
  its new wording at Finish, after the gap answers, so it would overwrite the new text. A Replace or Merge that was
  saved while the list was full still counts when an earlier answer is changed and there is room again.
  `_apply_one` now takes the whole answer; its callers are `_build` and `card_questions`, both in the same file.
- **Step 4 checks:** `tests/test_da_g36_full_list.py` is new (T2, T3, T6 second half, T7, T8, RX-n); this is new
  behaviour, so there is no red-first run. The f1, question popup, understand, g13, g16, g17, g23, g24, g25, g36,
  rule, record model and advice tests: 598 passed. Ruff clean.
- **Step 5, how it was built where the plan left room.** `propose_merge` also takes the request ID, for the
  rejected-reply log. When he picked a criterion, only that one is sent to the AI. The number check is the new
  `values_in` in `da_rule_conflicts.py` (10.0 = 10, and 1,000 = 1000). Three files more than the touch list: that one,
  `da_fake_onprem_server.py` (the pretend work server answers the new prompt with the scripted reply) and its test,
  which lists every scripted step. No existing function changed, so there are no callers to check.
- **Step 5 checks:** `tests/test_da_g36_merge.py` is new (T3a engine side). Its first run found one real mistake: the
  retry note named a lost 30 as "3E+1", which the AI could not have understood; fixed. With the pretend server, rule
  conflict and Understand agent tests all green. Ruff clean.
- **Step 6, what the real browser found, and how it was built because of it.**
  1. "Merging..." did not show until the AI call was over. Cause: Dash holds a callback back while one of its inputs
     is still being worked out. So the browser code copies the reply into a second store, which has no declared link
     to the call, and the Next / "Merging..." callback reads that one.
  2. A card that was drawn again asked the AI a second time. Cause: an empty browser store takes back its old data
     when it is drawn again. So the three merge stores start with number 0, which no ask can have.
  3. At 1366 x 768 the joined text was behind Back and Next, so he could have pressed Next without reading it. The
     card now scrolls to its lower end when Replace or Merge is picked, when the AI answers, and when a red line
     appears. "Merging..." stands above the dropdown.
- **Step 6, other choices.** A redraw while the AI still works asks once more, because the first answer belongs to
  the old card. Switching from Replace to Merge keeps the criterion he picked. The card also shows the old text for
  Replace. `perform_popup` puts the criterion box in place of the reason box, so `popup_next` got no new argument
  for it. The engine part is `merge_proposal` in `da_understand_answers.py` (one file more than the touch list), and
  the browser tests are in two files, `test_da_g36_browser.py` and `test_da_g36_redraw.py`. No style file changed.
  Two pictures with made-up data: `docs/g36-full-list-1366.png` and `docs/g36-merge-1366.png`.
- **Step 6 checks:** the f1, question popup, understand, g12, g13, g16, g17, g24, g25, g29 and g36 tests: 840 passed.
  After the scroll change (item 3), the card's browser tests again: all passed. Ruff clean.
- **Full batches on 36aee4d (steps 1 to 6, 23 Dec):** `tests/ops` 735 passed; `test_da_a*` 928 passed, 1 skipped (one
  Admin browser test needed its retry: `test_catalog_view_in_the_address`); `test_da_[b-f]*` 1068 passed, 2 xpassed;
  `test_da_[g-q]*` 1707 passed, 1 skipped; `test_da_[r-s]*` 1107 passed (the G12 safety net is here);
  `test_da_[t-z]*` 620 passed, 1 failed; `test_d[!a]*` 120 passed. The other two patterns of batch 5 match no file.
  Ruff clean, smoke check passed.
- **The one failure was from step 6 and is fixed:** `test_da_workspace_screen.py` counts the page's callbacks, and the
  card added three. The count goes from 30 to 33, with a line that names them, as earlier fixes did. The file passes
  when run again. The `test_da_fake_onprem_server.py` failure of the last run did not come back.
- **Step 7 red first** (`tests/test_da_g36_rounds.py`, with only the new session field added): 4 failed, 3 passed.
  Sample: `Left contains 2 more items, first extra item: 'desert parcel'` (4 gaps were asked on a full list). **Green
  after the change:** 7 passed.
- **Step 7, how it was built where the plan left room.** A new `criteria_full(record)` in `da_understand_rules.py`
  answers "is the list full" in all places that ask it (one file more than the touch list). In the first round, the
  gaps after the first two are not named; the check after that round names the ones that are still found. A check
  that could not run changes nothing about the round. T11 is in the same test file. The two pictures were made in
  step 6. Parked: G36-a and G36-b, and the number 12 in G19-a is corrected.
- **Full batches on 2bb52be (steps 1 to 7, 23 Dec):** `tests/ops` 735 passed; `test_da_a*` 928 passed, 1 skipped;
  `test_da_[b-f]*` 1068 passed, 2 xpassed; `test_da_[g-q]*` 1714 passed, 1 skipped; `test_da_[r-s]*` 1107 passed (the
  G12 safety net is here); `test_da_[t-z]*` 621 passed; `test_d[!a]*` 120 passed. Total: 6293 passed, 2 skipped, 2
  xpassed, 0 failed. Batch 5 is split into the last three patterns; its other two patterns match no file. Batch
  `[b-f]` went over the 15 minute limit of the tool, was moved to the background and finished there (943 seconds).
  Ruff clean, smoke check passed.
- **Code review round 1: 1 Must fix, 1 Should fix, 5 FYI.** Must fix: the counts above were not in the plan yet; added.
  Should fix: a lost space in `EXCEPTION_OFF_MESSAGE` (`da_understand_flow.py`), put back; this is the only code change
  after the full batches. FYI 1 (a red line scrolls every question card to its lower end) and FYI 2 (an earlier
  card that no longer fits opens at any Next) go into the PR body. FYI 3 to 5 are parked as G36-c. The Z5 answer is no: no
  working function, button or saved data marked "stays" was changed or lost.
- **Code review round 2: PASS, 0 Must fix, 0 Should fix, 3 FYI.** The FYI items are about files that are in no commit of
  this fix (the queue file, test pictures and a stray file).
- **CI fix on PR #220 (23 Dec, tests only).** Both CI runs failed in `test_t12_the_open_dropdown_shows_the_criteria_and_nothing_overlaps`:
  the dropdown's text was still empty when the test read it. Cause: the dropdown (Mantine Select, value held by Dash)
  writes its text in a later drawing step, not in the click itself, and the test read it at once. The test passes on
  the laptop, so a temporary test measured the gap in the browser: the text is empty right after the click and "AC-20:"
  appears after 18 to 22 ms at normal speed, 106 to 128 ms with the processor slowed 4 times, 467 to 540 ms at 10
  times and 2.5 to 3.5 seconds at 20 times. The pick arrived in all 8 runs, so the app is not changed. The test now
  waits for the text (`_wait_pick`). Two other places in `tests/test_da_g36_browser.py` read it without a wait and now
  use the same helper. After the change: both files 9 passed, ruff clean, smoke check passed. No new code review round
  was run for this test-only change.
