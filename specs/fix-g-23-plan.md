# Fix G23 plan: Understand catches contradicting criteria, one revision per edit

Spec: `specs/fix-g-23.md`. Branch `phase-g-fix-23`, cut from `origin/auto/phases-7-10` at cc01959
(G22 merged, PR #163). G13 Part 0 (Z1 to Z5) applies; how it is met is in "Safety net" below.

## U3: the cause (G23-4: written before any U3 code change)
`_outcome_conflicts` (src/agents/da_rule_conflicts.py:128-149) only compares two criteria when
Given **and When** are equal after `_norm` (lines 136-140, the G12 Q7 rule "a different When is a
different case"). G13 L1 reads `18.0` and `18` as the same number, so the Given of AC-12 and AC-1
match; but AC-11 and AC-12 are worded with a different When, so the pair is skipped. That is the
reason the compare stayed quiet. It also never looks at the Output list or the summary at all.
Decision: the compare itself is **not changed** (a different When really is a different case, and
L1's number rule stays as it is). What AC-11/12 need is looked at by U1 (plain code, uses Then vs
the Output list: no Given/When compare) and U2 (AI reads all criteria and the summary). Both
read every criterion through `texts_of` / the record, so they do see AC-11 and AC-12.
Proof, written first as characterisation tests that pass on the untouched code (Z2): two criteria
with equal Given (`18.0` vs `18`), different When wording and different Then give no
`CONSISTENCY:outcome` conflict. If step 2 shows this reading is wrong, the plan is corrected
before any change to `_outcome_conflicts`.

## W15-9 (check and report only)
"Against the code 0/0/0" and an empty Tester's checks table: read in step 7 from the code that
fills those cells, and the answer goes in the PR body (expected or not for CVDA-2026-0024).

## Safety net (Z1 to Z5)
- Z1: step 1 runs the 5 batches on the untouched branch, plus the G12 regression tests, and writes
  the counts below. Red before any G23 code: stop and open `needs-gian`.
- Z2: step 1 also adds characterisation tests (pass on untouched code) for what Parts 1 to 4 touch:
  `_outcome_conflicts` with a different When; the G9 rule check prompt keeps its LOGIC line; the
  Refine `revise` failure message; the code banner; `cap_hit_twice` counting of a plain failed build.
- Z3 touch list, per step, below. A file not on the list gets one line of reason in this plan.
- Z4: after every step the batch run (Z1 list) must be green; old tests are edited only where the
  spec changes that exact behaviour, and the step names the spec line.
- Z5: the code review gets the question "does this change anything the spec does not name?".

## Decisions
- U1 conflict rule is `CONSISTENCY:output` (blocks Confirm like `CONSISTENCY:outcome`; `":"` in the
  rule means `apply_rewords` never pastes it by itself). `_rule_exists` rejects `CONSISTENCY:...`,
  but plain conflicts do not go through `keep_real_conflicts` (only AI ones do): no change there.
- U1 fix text = the criterion's own Then with the quoted value swapped for the Output value, so
  every number and other fact is kept; the "Recommended" option is shown only for a negative
  criterion and only when exactly one output value says invalid/error/not (`INVALID INPUT`
  style). With several candidates there is no Recommended.
- "Add it to the outputs" appends the quoted value to `record.outputs`; the conflict is then gone
  at the next check (U1 reads `outputs`).
- U2: the LOGIC conflict from the AI names one place; its `why` names both criteria. The card shows
  both ids and both results; options are Use the other result, and My own answer.
  Typing the first criterion's own result again is allowed (G13 L2 `replaced_results` already
  stops two checks from looping).
- U4 fires only when **no** sentence anywhere in the record holds a limit word together with a
  number; answering writes `Limit: <his words>` into `inputs`, which then satisfies it. This is
  cheaper than tracking each sentence and matches "a number anywhere in the same sentence".
- U5 uses plain code only (no AI): a decision whose text has "for all failures", "every failure",
  "always print" or "all errors" and a quoted or capitalised result, against an accepted criterion
  whose Then has a different quoted result. "Change the criterion" reuses the Refine requirement
  lane (the same path as My edit is right, `da_refine_edit.edit_right` -> `suggest` + `choose_lane`)
  with the criterion pre-filled; "Change the decision" reuses the Approach "Change something".
- R3: a typed "Change AC-n to: Given ..., when ..., then ..." is parsed in `revise`
  (da_refine_lanes.py:307) before the AI call; its ops overlay the AI reply (a typed op beats an AI
  op for the same id). The accumulated `pending_feedback` is re-read each time, so a second
  correction still carries the first. Unknown `field_updates` names are dropped (logged), not
  reported with their name.
- R4: new `RefineState.revise_unclear: bool = False` (old saved states read False). At
  `STEP_REQ_REVISE` the screen shows Try again only when it is False; when True the text box is
  open (placeholder = the R4 sentence) and Try again is absent. Technical failure (AI error or
  timeout, `result is None or not result.ok`) keeps today's Try again.
- E1: "did not run tests" = the last round's failing tests all end in an exit type
  (`EXITS`), the G21 A1 test already used by `failed_counts`; a new helper
  `all_could_not_test(layer_b)` in `da_error_text.py` shares that one condition (and
  `failed_counts` calls it, so there is no second way). Not counted = `add_build_result` is not
  called (the in-a-row count stays as it was). Import errors in a test file and sandbox errors are
  **not** exits today; they stay counted. Named in the PR body as a known gap (the spec says
  "reuse Could not test, do not add a second way").

## Steps
1. **Baseline and characterisation (Z1, Z2).** Run the 5 batches and `ruff check .` and the smoke
   check on the untouched branch; write counts in "Results". Add `tests/test_da_g23_baseline.py`
   (pins the U3 cause above, the revise failure text, the banner, a plain failed build counting).
   Touch: tests/test_da_g23_baseline.py, this plan. Commit "G23 step 1".
2. **Part 1a: U1 + U3.** `da_rule_conflicts.py`: `_output_conflicts` (quoted values in `outputs`
   via the existing `_QUOTED`; negative-scenario test uses `kind`), added to `plain_conflicts`;
   `OUTPUT_RULE = "CONSISTENCY:output"`. `da_question_popup.py`: card text and options for that
   rule. `da_understand_answers.py` `_apply_conflict`: "Use '<value>'" and "Add it to the
   outputs". Tests: G23-1, G23-2, G23-4 (the plan states the cause: a test reads this file).
   Touch: da_rule_conflicts.py, da_question_popup.py, da_understand_answers.py, new test file.
3. **Part 1b: U2 + U4.** `src/data/da_rule_check_prompt.md` (the grouping paragraph, LOGIC);
   `da_question_popup.py` LOGIC card text names both criteria; `da_rule_conflicts.py` limit check
   as plain gaps (word list; one gap per record) merged where `plain_conflicts` is used
   (`da_rule_check_agent.py`/`da_understand_rules.py`, found in the step); gap answer writes
   `Limit:` into `inputs`. Tests: G23-3, G23-5.
   *A run stops after its third step: next text "builder continue Fix G23 from step 4".*
4. **Part 1c: U5.** `da_approach_checks.py` pure function `decision_conflicts(record)`; the Accept
   gate in `accept_approach` (da_approach_flow.py:487) blocks with the spec's sentence and shows
   two buttons; "Change the criterion" opens the requirement lane with the criterion pre-filled.
   Test: G23-6. Touch: da_approach_checks.py, da_approach_flow.py, da_approach_actions (the
   button list, found in the step), new test file.
5. **Part 2: R1 to R4.** `da_refine_edit.py` (`_Failure` lists every failing test; pre-fill names
   all), `da_refine_lanes.py` `revise` (typed ops, message), `da_refine_checks.py`
   (`_field_update_problems` drops unknown names), `da_refine_models.py` (`revise_unclear`),
   `da_refine_actions.py` (buttons and text box at `STEP_REQ_REVISE`). Tests: G23-7, G23-8, G23-9
   and a search test that no chat message holds an internal field name (`rule_notes` and the
   other non-allowed `RequestRecord` field names).
6. **Part 3 + 4: S1, E1, E2.** `da_developer_assistant_page.py:464` hides the badge once code is
   written (the constant stays the single source; `CODE_WRITTEN_BANNER` is no longer drawn there:
   its test is changed on spec line S1). `da_error_text.py` helper; `da_build_loop.py:1456` skips
   `add_build_result` and says the E1 sentence. Tests: G23-10, G23-11.
7. **Old data, W15-9, checks.** Old-data pack rows (the two "Saved data" lines), the W15-9 report,
   5 batches, `ruff check .`, smoke check. Then code review (max 3 rounds), PR into
   `auto/phases-7-10`.

CLAUDE.md "Current phase" is updated in the first build step (step 1 commit).

## Results
- Not run yet.
