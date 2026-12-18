# Fix G24 plan: the revision checkpoint after "My edit is right"

Spec: `specs/fix-g-24.md`. Branch `phase-g-fix-24`, cut from `origin/auto/phases-7-10` at f1d50c5
(G23 merged, PR #174; the local `auto/phases-7-10` was stale, so origin was merged in). G13 Part 0
(Z1 to Z5) applies; see "Safety net". No step touches `ops/` or `.claude/`. Files are staged by
name.

## Panel check against the code (plan step 1 of every list in the spec)
Checked by reading the code at the start of the branch. Every listed item exists, so nothing stops.
- Build & Test panel after a failed check: `da_refine_actions._edit_buttons` gives Fix my edit and
  "My edit is right, the requirement was wrong"; Re-scan, Restore and Get help come from the build
  panel. All stay. Only the After text of My edit is right changes (V1).
- Revision proposal: `da_refine_lanes.checkpoint_text` (Before/After block, G23 R1),
  `_missed_line`, `LANE_STEPS[STEP_REQ_CHECKPOINT]` (Confirm v2, Cancel revision, text box Correct
  something) all exist. The chat line "conflicts with the rulebook's constraint" is not a fixed
  line today: it comes from the revision AI's reply (`revise_record`); V1 replaces it.
  The red "reload" line is `STALE_MESSAGE` (`db_tbl_da_understand.py:29`). "Answer the questions
  above first." and "The screen was out of date. Here is the latest." do not exist yet (new).
- Question card: the G12/G16 card exists (`da_question_popup.py`, `da_question_popup_layout.py`);
  today only Understand and Approach feed it. The numbered rows are `da_refine_rules.rule_buttons`
  (keys `rc:use:N`) and the paragraph is `rule_note`, both drawn from `get_refine_bar`.
- Summary tab "Rule notes": drawn from `record.rule_notes` (`da_developer_assistant_page.py:1682`).
  The badge is untouched.
- Saved values: record `version`, `RefineState.revision`, `check_conflicts`, `check_gaps` exist.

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
So the cause is exactly the "likely" one in the spec: a write that moved the revision, followed by
no redraw. The same gap exists for any `RefineError` raised after a save; V4 fixes it in the
shared callback (`handle_refine_button`), not only for Confirm v2.
Fix: on `StaleRevisionError` the callback redraws (refresh + 1) and puts the V4 line in the chat
message ("The screen was out of date. Here is the latest."); on a `RefineError` that was raised
after a save, the callback also redraws. `STALE_MESSAGE` stays for other screens (they are not
named in the spec); the Refine screen never shows it. A search test (G24-7) scans the Refine
callback and layout files for "reload".

## V2 and V3: where the checkpoint check stands today (read from the code)
- `check_record` returns every conflict. `check_lines` and `open_items` do not filter by
  `RuleConflict.blocks` (G13 L5 is only applied in `da_understand_rules.open_conflicts`). That is
  the V2 cause: an FYI rule (CV-PY-001) blocked Confirm v2.
- `run_rule_check` checks the whole record; gaps come back for every part. That is the V3 cause.
  The changed criteria are known: `diff_records(old, proposed)`.

## Safety net (Z1 to Z5)
- Z1: step 1 runs the 5 batches on the branch before any G24 code and writes the counts here, plus
  the G12 regression tests. Red before G24 code: stop, open `needs-gian`.
- Z2: step 1 adds characterisation tests (pass on untouched code): `check_lines` lists an FYI
  conflict; `_Failure.pre_filled` text; `rule_buttons` key shape; `STALE_MESSAGE` on a second
  click. Steps 2 to 4 change these on purpose and name the spec line.
- Z3 touch list is per step below. A file not on a list gets one line of reason in this plan.
- Z4: after every step the batch run must be green; an old test is edited only where the spec
  changes that exact behaviour, and the step names the V line.
- Z5: the code review is asked "does this change anything the spec does not name?".

### Z1 counts (before any G24 code)
(to fill in step 1)

## Steps (at most 3 per run; the run stops after step 3 and continues from step 4)

1. **Z1 baseline and V1 (G24-1, G24-2).** Run Z1, write the counts. Characterisation tests.
   V1: in `da_refine_edit.py` add `_Failure.actuals()` reading the newest tested round's evidence
   (`da_build_flow._latest_evidence` shape: test id -> lines, the `actual` of the failing line).
   `edit_right` stores the broken criteria with their Actual value on the pending feedback
   (`pre_filled` gains "It actually returns: <actual>"), and `lanes.revise` for source
   `failed_check` builds the After by plain code: the criterion's Then with its quoted expected
   value replaced by the Actual (a pure function `after_from_actual(criterion, expected, actual)`
   in a new `src/agents/da_refine_actual.py`), applied as a typed-style criterion op (the G23 R3
   path already skips the AI when everything is typed). The chat line is fixed text:
   "Your edit changes what AC-11 expects: before '<old>', after '<actual>'." and the AI reply's
   reason is dropped. No Actual found for a test: that criterion falls back to today's AI path
   (named in the PR). Touch: `da_refine_edit.py`, `da_refine_lanes.py`, new `da_refine_actual.py`.
   Tests `tests/test_da_g24_actual.py`: fake AI call count is 0 for the After (G24-1); the line
   matches the fixed text and holds no `CV-` id (G24-2).
2. **V2 and V3 (G24-3, G24-4, G24-5).** `check_record` splits conflicts by `blocks`: only blocking
   ones go to `check_conflicts`; the rest become `rule_note_lines` stored on the proposed record's
   `rule_notes` (saved in v2 on Confirm, shown on the Summary tab). V3: after the check, keep only
   conflicts and gaps whose criterion is in `diff_records(old, proposed)` or whose `why` names a
   changed criterion or the summary; drop a gap whose case an existing criterion already answers
   (G12 Q3 compare with G13 L1 numbers, reuse `da_rule_conflicts`). Touch: `da_refine_lanes.py`,
   `da_refine_rules.py`, `da_understand_rules.py` (reuse only; no change expected). Tests
   `tests/test_da_g24_checks.py`.
3. **V4 and V5, server side (G24-7, part of G24-4, G24-8 logic).** The callback fix of "V4: the
   cause". V5: `confirm_revision` ignores a second confirm for a version that is already saved
   (no change, no error); Confirm v2 is greyed while `open_items` holds a blocking question, with
   the line "Answer the questions above first." (`get_refine_bar`). Touch:
   `da_refine_callbacks.py`, `da_refine_lanes.py`, `da_refine_actions.py`. Tests
   `tests/test_da_g24_stale.py`.
4. **V6 (G24-9).** `src/agents/da_refine_questions.py` builds `Question` objects from
   `RefineState` (conflicts then gaps, same options as `da_question_popup`), keys prefixed
   `revision:`. Answers are applied through the existing `perform_rule_button` code (so nothing
   new is decided in the layout). `da_question_popup_callbacks` routes `revision:` keys;
   `da_developer_assistant_page_callbacks` draws the card at the checkpoint (also after F5);
   `rule_buttons` and `rule_note` stop being drawn (kept only to read old data). Old saved
   conflicts are read into the card (G24 old-data row). Touch: those files plus
   `da_question_popup.py`.
5. **Browser tests and old-data pack (G24-8, G24-9, G24-10).** Playwright tests (skipped with no
   browser); `tests/da_old_shapes.py` gains the old-button-form row.
6. **Final.** Smoke check, ruff, 5 batches, code review (max 3 rounds), PR into
   `auto/phases-7-10`.

## Known risks
- V6 is the largest piece (a third source for the card). Kept small by reusing
  `perform_rule_button` for every answer.
- V1 needs the Actual from the stored evidence; a test that recorded none uses the AI path.
