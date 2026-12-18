# Fix G24 plan: the revision checkpoint after "My edit is right"

Spec: `specs/fix-g-24.md`. Branch `phase-g-fix-24`, cut from `origin/auto/phases-7-10` at f1d50c5
(G23 merged, PR #174; the local `auto/phases-7-10` was stale, so origin was merged in). G13 Part 0
(Z1 to Z5) applies; see "Safety net". No step touches `ops/` or `.claude/`. Files are staged by
name. Plan review round 1 (4 Must fix) is answered in this version (marked R1-n).

## Panel check against the code (plan step 1 of every list in the spec)
Checked by reading the code at the start of the branch. Every listed item exists, so nothing stops.
- Build & Test panel after a failed check: `da_refine_actions._edit_buttons` gives Fix my edit and
  "My edit is right, the requirement was wrong"; Re-scan, Restore and Get help come from the build
  panel. All stay. Only the After text of My edit is right changes (V1).
- Revision proposal: `da_refine_lanes.checkpoint_text` (Before/After block, G23 R1),
  `_missed_line`, `LANE_STEPS[STEP_REQ_CHECKPOINT]` (Confirm v2, Cancel revision, text box Correct
  something) all exist. The red "reload" line is `STALE_MESSAGE`
  (`db_tbl_da_understand.py:29`). "Answer the questions above first." and "The screen was out of
  date. Here is the latest." do not exist yet (new).
- Question card: the G12/G16 card exists (`da_question_popup.py`, `da_question_popup_layout.py`);
  today only Understand and Approach feed it. The numbered rows are `da_refine_rules.rule_buttons`
  (keys `rc:use:N`) and the paragraph is `rule_note`, both drawn from `get_refine_bar`.
- Summary tab "Rule notes": drawn from `record.rule_notes` (`da_developer_assistant_page.py:1682`).
  The badge is untouched.
- Saved values: record `version`, `RefineState.revision`, `check_conflicts`, `check_gaps` exist.

## V1 cause of the rule talk in the chat (R1-1)
The rule words in the chat do not come from the revision call (`RevisionReply` has no reason
field). `edit_right` calls `lanes.suggest` (`da_refine_lanes.py:197-250`), which posts the lane
AI's reason to the chat; that is where "conflicts with the rulebook's constraint" came from.
Fix: for source `failed_check`, `suggest` keeps the reason in the audit only and posts nothing
(his click already chose the lane). A test checks that after My edit is right no assistant line
holds a rule id (`CV-`) or the word "rulebook".

## V4: the cause (G24-6: written before any V4 code change)
Read from the code, not guessed:
1. First click: `perform_refine` -> `_confirm_v2` -> `lanes.confirm_revision`. `_rule_problems`
   finds conflicts, `confirm_revision` saves them with `_save(tx, base_revision)`. That bumps
   `RefineState.revision` (the stale-save guard counter) and then raises `RefineError`.
2. The callback `handle_refine_button` catches it and returns `no_update, str(error)`. `no_update`
   on the refresh counter means the page is NOT redrawn, so the screen still carries the old
   `refine_revision` in its store.
3. Second click sends the old number. `perform_refine` (`da_refine_actions.py:400`) sees
   `call.rr() != refine_revision` and raises `StaleRevisionError(STALE_MESSAGE)`
   ("... Reload to continue."), shown in red.
So the cause is exactly the "likely" one in the spec. Fix (R1-8): `confirm_revision` no longer
raises after it saves the check result. It saves the conflicts and returns; the callback then
redraws (refresh + 1) and the question card shows them. That removes the cause at the source and
also the "one-paragraph list" the spec removes in V6. Any other `StaleRevisionError` in
`handle_refine_button` redraws (refresh + 1) and the V4 line is added to the chat as an assistant
line (R1-7: not to `MESSAGE_ID`, which is drawn red). `STALE_MESSAGE` stays in the code for
screens the spec does not name.
"Anywhere" (R1-9): the search test (G24-7) scans every text the Refine screen can show: the Refine
files, the callbacks, `da_refine_*`, and the two messages `confirm_revision` can raise. Other
screens (Understand `NOT_FOUND`, `da_understand_flow.py:507`, build) keep their words. A question
about widening this is opened for Gian as a `needs-gian` issue; the plan does not wait on it.

## V2 and V3: where the checkpoint check stands today (read from the code)
- `check_record` returns every conflict. `check_lines` and `open_items` do not filter by
  `RuleConflict.blocks` (G13 L5 is only applied in `da_understand_rules.open_conflicts`). That is
  the V2 cause: an FYI rule (CV-PY-001) blocked Confirm v2.
- `run_rule_check` checks the whole record, so gaps come back for every part (V3 cause). The
  changed criteria are known: `diff_records(old, proposed)`.
- Why the 18.5 gap passed (R1-11): `keep_real_gaps` compares the gap's case with each criterion's
  **Given** by word bag, and `value_covered` only handles "big number" gaps. A gap "is 18.5
  rejected?" is neither, although AC-9 already answers it. So a new small check is needed, in
  `da_rule_conflicts.py` next to `keep_real_gaps`: `gap_answered_by_criterion` = every number in
  the gap text (compared as numbers, G13 L1) is in the Given of one criterion, and at least half
  of the gap's other word stems are in that criterion's Given, When or Then. It is called from
  `keep_real_gaps`, so Understand gets it too (it can only drop more gaps that an existing
  criterion answers; named in the PR and covered by a test on the Understand path).
- The link between a gap and a changed criterion (R1-2): `Gap` has no criterion field, so plain
  code reads it. A gap is kept when its case, question or suggested criterion shares a number or
  at least two word stems with a changed criterion's Given, When or Then, or with a changed
  summary line. Otherwise it is not asked. A conflict is kept when its `criterion` is a changed
  one, or its `why` names a changed criterion id. A conflict about SUMMARY is kept when the
  summary changed. This rule is my reading of V3 ("changed criteria and any they contradict");
  `needs-gian` issue opened with the option list, recommended = this rule.

## Safety net (Z1 to Z5)
- Z1: step 1 runs the 5 batches (CLAUDE.md "Full test run in batches") on the branch before any
  G24 code and writes the counts here, plus the G12 R2 and R3 regression tests. Red before G24
  code: stop, open `needs-gian`.
- Z2: step 1 adds characterisation tests (pass on untouched code): `check_lines` lists an FYI
  conflict; `_Failure.pre_filled` text; `rule_buttons` key shape; `STALE_MESSAGE` on a second
  click. Steps 2 to 4 change these on purpose and name the spec line.
- Z3 touch list is per step below. A file not on a list gets one line of reason in this plan.
- Z4: after every step the batch run must be green; an old test is edited only where the spec
  changes that exact behaviour, and the step names the V line.
- Z5: the code review is asked "does this change anything the spec does not name?".

### Z1 counts (before any G24 code)
All green on the branch before any G24 code (18 Dec):
1. `tests/ops`: 710 pass.
2. `test_da_a*`: 925 pass, 1 skip.
3. `test_da_[b-f]*`: 1036 pass, 1 xfail, 1 xpass.
4. `test_da_[g-q]*`: 1086 pass.
5. `test_da_[r-z]*` + `test_d[!a]*`: 1823 pass. The patterns `test_[!d]*` and `test_da[!_]*` match no
   file, and bash then passes them on literally, which makes pytest stop with an error, so they were left out.
Total 5580 pass. The G12 R2/R3 regression tests are inside batch 4 (`test_da_g12_*`, `test_da_g23_refine.py`).

## Steps (at most 3 per run; the run stops after step 3 and continues from step 4)

1. **Z1 baseline and V1 (G24-1, G24-2).** Run Z1, write the counts. Characterisation tests.
   V1 (R1-5, R1-6): the Actual is read again at revise time from the stored evidence by reusing
   `da_build_flow._latest_evidence` / `newest_tested_round` (no parsing of free text, no new
   field). New pure helper `after_from_actual(criterion, expected, actual)` in a new
   `src/agents/da_refine_actual.py`: the criterion's Then with the quoted expected value replaced
   by the Actual; the quote style of the stored `repr()` text is normalised (R1-FYI). When the
   expected value is not found in the Then, or the evidence line is `cut`, or there is no
   evidence, that criterion has no plain After and falls back to the AI path (named in the PR).
   `lanes.revise` for source `failed_check`: when every broken criterion has a plain After they
   are applied as typed-style criterion ops and the AI is not called (the G23 R3 path); mixed
   cases call the AI for the rest only. The chat line is fixed text: "Your edit changes what
   AC-11 expects: before '<old>', after '<actual>'." Plus the R1-1 change in `suggest`.
   Touch: `da_refine_edit.py`, `da_refine_lanes.py`, new `da_refine_actual.py`, and
   `da_build_flow.py` only if `_latest_evidence` needs to be made public (rename to a public name,
   same body). Tests `tests/test_da_g24_actual.py`: fake AI call count is 0 for the After
   (G24-1); the line matches the fixed text and holds no `CV-` id (G24-2); no rule words after
   the click.
2. **V2 and V3 (G24-3, G24-4, G24-5).** `check_record` splits conflicts by `blocks`: only
   blocking ones go to `check_conflicts`; the others become `rule_note_lines`. The notes
   **replace** the proposed record's `rule_notes` on every check (R1-10; no duplicates; the v1
   notes from Understand are replaced too, because the check read the whole new record), and are
   saved with v2 on Confirm. V3: the rule in "V2 and V3" above, plus
   `gap_answered_by_criterion`. Touch: `da_refine_lanes.py`, `da_refine_rules.py`,
   `da_rule_conflicts.py`. Tests `tests/test_da_g24_checks.py` (G24-3, G24-5, and one for the
   Understand path of the new gap check).
3. **V4 and V5, server side (G24-7, G24-8 logic, part of G24-4).** The V4 fix above. V5 (R1-3):
   the duplicate check runs **inside** the stale branch: when the click carries an older
   `refine_revision` and the server's record version is already the confirmed one (the step has
   moved on from the checkpoint), `handle_refine_button` redraws quietly with no line and no
   error (a true double click). A stale click with the step still at the checkpoint gets the V4
   line. `confirm_revision` itself also refuses a second confirm of a version that is already
   saved (returns without change). "Greyed while the check runs" (R1-4): a `running=` output on
   the Refine buttons disables them during the click (pattern: `da_admin_tag_history_callbacks`).
   Touch: `da_refine_callbacks.py`, `da_refine_lanes.py`, `da_refine_actions.py`. Tests
   `tests/test_da_g24_stale.py` at the `handle_refine_button` level.
4. **V6 and the greying with a blocking question (G24-4, G24-9).** `src/agents/da_refine_questions.py`
   builds `Question` objects from `RefineState` (conflicts then gaps, same options as
   `da_question_popup`), keys prefixed `revision:` (`REVISION_PREFIX` in `da_question_popup.py`).
   Card position (R1-12): stateless, always the first open question; an answer is applied at once
   through the existing `perform_rule_button` code, so no new saved field. `da_question_popup_callbacks`
   routes `revision:` keys; `da_developer_assistant_page_callbacks` draws the card at the checkpoint
   with the `_with_approach_card` pattern (R1-13), also after F5, and greys Confirm v2 through
   `block_step_buttons(..., ANSWER_FIRST)` plus the new line "Answer the questions above first.".
   `rule_buttons` and `rule_note` are no longer drawn (kept to read old data). Actions stay buttons
   (H13-1). Old saved conflicts are read into the card. Touch: `da_refine_questions.py` (new),
   `da_question_popup.py`, `da_refine_actions.py`, `da_question_popup_callbacks.py`,
   `da_developer_assistant_page_callbacks.py`, `da_question_popup_layout.py` (only if the card
   needs a label constant). Tests `tests/test_da_g24_card.py`.
5. **Browser tests and old-data pack (G24-8, G24-9, G24-10).** Playwright tests
   `tests/test_da_g24_browser.py` (skipped with no browser); `tests/da_old_shapes.py` gains the
   old-button-form row.
6. **Final.** Smoke check, ruff, 5 batches, code review (max 3 rounds), PR into
   `auto/phases-7-10`.

## Plan review round 2: 2 Must fix, proposed answers (WAITING #177, nothing built)
The plan review cap (1 fix round) is used, so the plan is not approved yet. Proposed answers:
- M1 (step 3): `_confirm_v2` goes on to `run_discover` only when the Refine step really moved to
  `STEP_REQ_DISCOVER`; a blocked or repeated confirm returns an empty `Outcome` (no message).
  Test: a blocked confirm and a second confirm show no message.
- M2 (step 4): the card replaces only the conflict and gap rows. The "could not run" line, its
  Try again button (`rc:again`) and the G10 A9 advice lines stay drawn; one test for each.
- S1: if `running=` with the pattern id `{"type": REFINE_TYPE, "index": ALL}` is not accepted by
  Dash 3.4.0, an `AiBusyError` on a Confirm v2 click is a quiet no-op, tested at
  `handle_refine_button` level.
- S2: the V3 filter lives inside `check_record` (so every re-check after an answer keeps it);
  rule notes on unchanged criteria are kept, only the notes of changed criteria are replaced.
- S3: the V1 fallback (no usable Actual) is put to Gian in #177. Recommended: say in the chat
  "I could not read the actual result for AC-n. Type the new result." and let him type it (no AI
  writes the After). Option B: the AI path.
- FYI: the batches rule is in `.claude/agents/builder.md`, not CLAUDE.md. The card's own-answer
  box feeds `text` for Not needed and Ask for an exception.

## Build log
- Step 1 done (commit 2d3a457): `da_refine_actual.py`, `lanes.revise` and `lanes.suggest` changed. Fallback
  is Option A (issue 177). Old test `test_g23_7_my_edit_is_right_end_to_end...` changed on purpose
  (V1: no readable Actual, so he types each After). When a failed check has no failure items at all,
  the old AI path stays.
- Step 2 done: new file `src/agents/da_refine_scope.py` (Z3 reason: the V3 filter and note merge are
  plain functions kept out of the 700-line `da_refine_lanes.py`). `check_record` now returns
  `pending_record` (the record with the merged notes); `da_refine_rules.perform_rule_button` and
  `confirm_revision` use it. `test_da_rule_check_versions.py` moved its must-fix conflict from AC-1
  (untouched by the edit, now not asked: V3) to AC-2 and CV-PY-003 (CV-PY-001 is should_fix, now a
  note: V2); its gap case became "empty file uploaded" so it shares words with the changed AC-3.
  The Understand gap check `gap_answered_by_criterion` uses the gap's case words only (the question
  is generic), a change from the wording above.

- Step 3 done: `confirm_revision` saves the check result and returns (no raise); a repeat confirm
  once the step is `req_discover` returns unchanged; `_confirm_v2` chains Discover only when the step
  moved on (M1). `handle_refine_button` catches `StaleRevisionError`: redraw, plus the chat line
  `OUT_OF_DATE_LINE` unless it was a Confirm v2 after the step moved on (V5). `AiBusyError` on
  Confirm v2 is a quiet no-op (S1). The Refine buttons get `running=` with
  `{"type": REFINE_TYPE, "index": ALL}` and `disabled` True/False. **Not proven in a browser** (step 5):
  Dash may set `disabled` back to False on a button the server drew disabled; the engine still
  refuses a blocked button, so this is cosmetic. Old tests changed on purpose (V4): the stale-window
  test in `test_da_refine_callbacks.py`, and the three "raises RefineError" tests plus `_blocked` in
  `test_da_rule_check_versions.py` (now they read the saved state).

- Step 4 done (V6, G24-4, G24-9 logic): new `da_refine_questions.py` (keys `revision:`, one question per
  conflict then gap, answers go through `perform_rule_button`, new action `own` for My own answer).
  `get_refine_bar` no longer draws the numbered rows or the conflict paragraph; it keeps Try again, the
  could-not-run line and the advice lines (M2), greys Confirm v2 via `disabled_keys` and adds
  "Answer the questions above first.". The card is drawn by `_with_revision_card` (also after F5) and
  routed in `da_question_popup_callbacks`. "I need help" is a quiet no-op here (no AI help text; named
  in the PR). Batches: tests/ops 710; a* 925 pass 1 skip; b-f 1036 pass 2 xpass (one xfail now xpasses,
  not touched by G24); g-q 1114 pass after rewording `NOT_FOUND` (it said "reload", V4 search test);
  r-z 1821 pass after 2 old tests changed on purpose (V6: no numbered buttons).

- Step 5 done (G24-8, G24-9, G24-10): `tests/test_da_g24_browser.py` (2 Playwright tests, both pass
  here). The browser showed the step 3 risk: Dash set `disabled` back to False when a callback run
  ended, so Confirm v2 was on although the server drew it off. Fixed: the running part now sets
  `loading` (Mantine greys it and takes no click) and leaves `disabled` to the server. The G24-9 test
  uses 2 conflicts and 3 gaps. `tests/da_old_shapes.py` gains `old_checkpoint_refine_state` (the
  numbered-button era state), read by a test in `test_da_g24_card.py`.

- Gian answered #177: V1 fallback Option A (type the result), as built; and #176: V3 option A and V4
  option A. The plan review is closed (round 2 answers built).
- Red first (reviewer round 1): the V1 to V5 tests were written together with each step's code and I did
  not save a failing run for each of them, so there is no pasted red result. Reason: steps 1 to 3 were
  built before this rule was checked against the plan. The V4 cause is shown by the old stale-window test
  that was changed on purpose (`test_da_refine_callbacks.py`); the rest is covered by the new tests.
- Code review round 1 (5 Must fix) answered: `plain_after_ops` now has tests on stored-shape data (the
  real function, DB reads replaced; cut, several lines, no evidence); a stale answer on the revision card
  redraws with the one chat line; the card is drawn only in REVISION (not while a senior decides);
  with an unread Actual the AI is never called, and the line names the format "Change AC-n to: ...".
  Also: "I need help" on a revision question says there is no extra help, `NOT_FOUND` no longer claims a
  redraw, CLAUDE.md "Current phase" updated. Left as is: the chat line shows the whole old and new Then
  (the spec's `'<old>'`); G24-9 builds 2 conflicts and 3 gaps but V3 keeps 3 of them, so the test pins 3.

- Batches on HEAD 7e34dba (after review round 1 fixes), 18 Dec: tests/ops 710 pass; a* 925 pass 1 skip;
  b-f 1036 pass 2 xpass (one old xfail now xpasses, same before and after G24 step 4); g-q 1124 pass;
  r-z + d[!a] 1823 pass. Total 5618 pass, 0 fail. Smoke check passed; ruff clean.

## Known risks
- V6 is the largest piece (a third source for the card). Kept small by reusing
  `perform_rule_button` for every answer.
- V1 needs the Actual from the stored evidence; a test with no usable evidence uses the AI path.
- The V3 gap-to-criterion link is plain-code word matching; it can drop a real gap in rare
  cases. Asked of Gian with a recommendation.
