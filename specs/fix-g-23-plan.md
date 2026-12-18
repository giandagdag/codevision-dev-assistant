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
  every number and other fact is kept. One "Use '<value>'" button is shown for the best value:
  for a negative criterion, the one output value holding "invalid" or "error" (words "not" and
  "no" are NOT matched, so 'NOT ELIGIBLE' never competes); it is Recommended only when exactly
  one value matches. Otherwise no Use button is shown (Add it to the outputs and My own answer
  stay). Test with the spec's own list: 'ELIGIBLE', 'NOT ELIGIBLE', 'INVALID INPUT' gives
  "Use 'INVALID INPUT'" Recommended. (M5)
- Review round 1 (6 Must fix) answered here. M1: `all_could_not_test(layer_b)` is true when the
  failing tests all end in an exit type, **or** `layer_b.load_error` has an exit `error_type`
  (a sys.exit while the test file loads is saved as `load_error`, not as fail/error tests; the
  G23-11 test builds that real shape). M2: question for Gian, issue #165 (import error in a test
  file also comes through `load_error`; step 6 builds `load_error` with an exit type now, and the
  non-exit load errors per the answer). M3: question for Gian, issue #164: the requirement lane
  needs a built request; **step 4 waits on #164**, steps 5 to 7 go on. M4: "code was ever
  written" is read from the append-only audit log: **any `workspace_written` event for this
  request** (Gian's answer on #166, Option A). `write_state` is NOT used (it goes back to
  `not_written` on a refine, check run and rebuild close). Checked in the code: the event is
  logged by `da_build_flow.save_write` (:456; a first build, a rebuild, a merge and a Refine bug
  build all write through this hop 2), `da_refine_flow.save_restore` (:424),
  `da_workspace_flow.prepare_download` (:372) and `da_workspace_flow._save_written` (:596). A check
  run writes no file (da_build_loop.py:1431), so it needs no event. The event is logged only when
  files were written, which is right: no file, no code written; the folder check writes an empty
  job and logs none. New helper `code_ever_written(conn, request_id)` in
  `src/agents/da_workspace_flow.py` (touch list, step 6) counts those events; the page builder
  passes the flag to the Understand, Approach and revision views. Step 6 test: a later build
  resets `write_state` to `not_written`, and the badge stays hidden.
  M5: above. M6: LOGIC card has one button per result: "Use '<result of AC-10>'" and
  "Use '<result of AC-11>'", plus My own answer. Picking a result writes it into the *other*
  criterion (the ids are found with `AC-\d+` in the conflict `why`, both must exist, else the
  card falls back to one-criterion wording).
- "Add it to the outputs" appends the quoted value to `record.outputs`; the conflict is then gone
  at the next check (U1 reads `outputs`).
- U2: see M6 above. Typing a criterion's own result again is allowed (G13 L2 `replaced_results`
  already stops two checks from looping). The same cards are drawn at the Refine v2 checkpoint
  (it runs the same rule check, da_refine_lanes.py:402); one test covers a U1 conflict there.
- U4 is checked sentence by sentence over the summary, inputs, outputs and criteria: a sentence
  with a limit word and no number is a gap, unless a `Limit: ...` line in `inputs` (what his
  answer writes) holds a number. The question wording follows the word found ("minimum" ->
  "What is the minimum?", "too short" -> "What are the minimum and maximum lengths?"). One line is
  added to the AI gap prompt (the AI half of the spec).
- U5 uses plain code only (no AI): a decision whose text has "for all failures", "every failure",
  "always print" or "all errors" and a quoted or capitalised result, against an accepted criterion
  whose Then has a different quoted result. "Change the criterion" reuses the Refine requirement
  lane (the same path as My edit is right, `da_refine_edit.edit_right` -> `suggest` + `choose_lane`)
  with the criterion pre-filled; "Change the decision" reuses the Approach "Change something".
- R3: a typed "Change AC-n to: Given ..., when ..., then ..." is parsed in `revise`
  (da_refine_lanes.py:307) before the AI call; its ops overlay the AI reply (a typed op beats an AI
  op for the same id). When the whole text is typed edits the AI is not called; when the AI
  fails but typed edits exist, they are applied anyway (no lost correction). Allowed fields =
  `INTERPRETER_FIELDS` (summary parts, inputs and outputs, scope, functional flow, and the other
  text fields the reader already allowed); the spec's list is a floor and `rule_notes`, advice and
  every internal field stay out. R1: after the proposal is built, plain code checks that every
  failing test's criterion (the failure items' criterion ids) is in the proposal; a missing one
  is named in the chat line so he sees it before Confirm v2. The accumulated `pending_feedback` is re-read each time, so a second
  correction still carries the first. Unknown `field_updates` names are dropped (logged), not
  reported with their name.
- R4: new `RefineState.revise_unclear: bool = False` (old saved states read False). At
  `STEP_REQ_REVISE` the screen shows Try again only when it is False; when True the text box is
  open (placeholder = the R4 sentence) and Try again is absent. Technical failure (AI error or
  timeout, `result is None or not result.ok`) keeps today's Try again.
- E1: see M1/M2 above. A new helper `all_could_not_test(layer_b)` in `da_error_text.py` is the
  one place that decides; `failed_counts` calls it for its exit case (no second way). Not counted
  = `add_build_result` is not called (the in-a-row count stays as it was). Sandbox errors stay
  counted. ANSWERED #165 (Gian, 18 Dec): Option A, not counted = "Could not test" OR the test file
  failed to load (`load_error`, any type); sandbox errors stay counted, parked as G23-a.
- U5 checks both `record.decisions` (Understand) and the approach's decisions
  (`ApproachVersion.decisions`, da_approach_models.py:165): `decision_conflicts(record,
  approach)`. Its second button waits on #164 (see M3).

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
4. **Part 1c: U5. WAITING #164** (the "Change the criterion" path). The blocking half (plain
   `decision_conflicts(record, approach)` in `da_approach_checks.py`; `accept_approach`
   (da_approach_flow.py:487) refuses with the spec's sentence; "Change the decision" reuses the
   existing Change something button) does not depend on the answer and is built when the step is
   reached; the "Change the criterion" button is built after #164 is answered. Test: G23-6.
   Touch: da_approach_checks.py, da_approach_flow.py, the approach button list
   (`src/agents/da_approach_actions.py` or the file that holds `ACCEPT_APPROACH_OPTION`), new
   test file `tests/test_da_g23_approach_decisions.py`.
5. **Part 2: R1 to R4.** `da_refine_edit.py` (`_Failure` lists every failing test; pre-fill names
   all), `da_refine_lanes.py` `revise` (typed ops, message), `da_refine_checks.py`
   (`_field_update_problems` drops unknown names), `da_refine_models.py` (`revise_unclear`),
   `da_refine_actions.py` (buttons and text box at `STEP_REQ_REVISE`). Tests: G23-7, G23-8, G23-9
   and a search test that no chat message holds an internal field name (`rule_notes` and the
   other non-allowed `RequestRecord` field names).
6. **Part 3 + 4: S1, E1, E2.** `da_developer_assistant_page.py:464` hides the badge once code was
   ever written (flag read from saved state, M4; the constant stays the single source;
   `CODE_WRITTEN_BANNER` is no longer drawn there: its test is changed on spec line S1); the
   caller that builds the page passes the flag for every view. `da_error_text.py` helper;
   `da_build_loop.py:1456` skips `add_build_result` and says the E1 sentence. Tests: G23-10
   (also a revision view after a build), G23-11 (the real load-time SystemExit shape).
7. **Old data, W15-9, checks.** Old-data pack rows (the two "Saved data" lines), the W15-9 report,
   5 batches, `ruff check .`, smoke check. Then code review (max 3 rounds), PR into
   `auto/phases-7-10`.

CLAUDE.md "Current phase" is updated in the first build step (step 1 commit).

## Touch list additions (Z3, plan review round 1)
Step 1: CLAUDE.md (Current phase line), this plan. Step 3: also
`src/agents/da_understand_answers.py` (Limit answer), `da_understand_rules.py` /
`da_rule_check_agent.py` (where plain gaps are merged). Steps 3, 5, 6, 7: new test files
`tests/test_da_g23_<part>.py`. G12 safety-net tests: the `tests/test_da_g12_*.py` files plus the
existing G13 L-tests (`tests/test_da_g13_*.py`); step 1 lists the exact names it ran.

## Results
- Step 1, Z1 baseline on the untouched branch (all green): `tests/ops` 691 pass; `test_da_a*` 925
  pass, 1 skip; `test_da_[b-f]*` 1036 pass, 2 xpass; `test_da_[g-q]*` 1028 pass; batch 5 1823 pass.
  Batch 5 was run as `tests/test_da_[r-z]*.py tests/test_d[!a]*.py`: the patterns `test_[!d]*.py`
  and `test_da[!_]*.py` match no file (pytest refuses an unmatched `[...]` path). Same files covered.
  `ruff check .` clean. Smoke check passed (42 lines).
- Steps 2 and 3 (U1, U3, U2, U4), after step 3: `tests/ops` 691 pass; `test_da_a*` 925 pass, 1 skip;
  `test_da_[b-f]*` 1036 pass, 2 xpass; `test_da_[g-q]*` 1053 pass (the +25 are the new G23 tests:
  baseline 5, outputs 9, logic/limits 11); batch 5 1823 pass. `ruff check .` clean. Smoke check
  passed. New files: `tests/test_da_g23_outputs.py`, `tests/test_da_g23_logic_limits.py`. Step 3
  also touched `da_rule_check_agent.py` (plain limit gap merged first) and `da_understand_answers.py`
  (limit answer; `_resolve_plain_gaps` skips the limit case so his numbers are not sent to the AI).
- Step 1, Z2: `tests/test_da_g23_baseline.py` 5 pass on untouched code: U3 cause (different When is
  skipped; same Given and When still conflicts), the two banners, the LOGIC line of the rule check
  prompt, the revise failure line. The `cap_hit_twice` count of a plain failed build is pinned by
  the existing build-loop tests (G21 and `test_da_build_loop.py`), not by a new test.

- Step 4 (U5), 18 Dec: #164 ANSWERED Option B (see spec "Decisions"): the criterion is changed in
  Understand, no v2. Built: `decision_conflicts` (da_approach_checks.py), `_accept` refuses with the
  spec sentence (covers Accept approach and the limit-reason path); "Change the decision" is the
  existing Change something button. `tests/test_da_g23_approach_decisions.py` 5 pass; approach flow
  and screen tests 92 pass; ruff clean.
  PARKED step 4 (the "Change the criterion" button): Option B needs the confirmed request to go back
  to Understand from APPROACH_PROPOSED. There is no such move: `ALLOWED_MOVES` has none, and the
  Discover and Approach rows saved on the confirmed record would have to be retired. That is a new
  flow, not in the plan or the spec; not guessed. The block message already says to change the
  criterion in Understand. Severity High (no column), so the worker note says "stopped before code
  review" and the chief asks Gian how to build it (needs-gian).

- Step 5 (R1 to R4), 18 Dec: `da_refine_edit.py` (`_Failure` keeps every failing item; pre-fill names
  each test and criterion), `da_refine_checks.py` (`typed_criterion_ops`; unknown `field_updates`
  names dropped and logged), `da_refine_lanes.py` (`revise`: typed edits first, the AI is skipped
  when the new text is only typed edits, typed beats AI per id, typed edits apply if the AI fails;
  `_missed_line`; `REVISE_UNCLEAR_LINE`), `da_refine_models.py` (`revise_unclear`),
  `da_refine_actions.py` (open box, no Try again; Send works at `req_revise`). The AI-not-called
  rule reads the text he just typed, not the saved feedback. When the correction is unclear the
  chat repeats only problems that start with "AC-" (so the old "AC-99 does not exist" line stays).
  `tests/test_da_g23_refine.py` 8 pass; 7 old refine test files (72 tests) pass unchanged; ruff clean.

- Step 6 (S1, E1, E2), 18 Dec: S1: `code_ever_written(settings, request_id)` in
  `da_workspace_flow.py` (one query on `workspace_written`); `_draw_page` reads it once and passes
  `code_written` to `render_workspace`, `render_discover_workspace` and `render_approach_workspace`;
  the badge is not drawn when true; `CODE_WRITTEN_BANNER` removed (spec S1). Old F9c tests in
  `test_da_build_screen.py` changed on spec line S1 (badge hidden, not green). The senior inbox
  screens (`da_inbox_page_callbacks.py`) still use the default (badge shown): not on the touch list,
  reported as a risk. E1: `all_could_not_test` + `NOT_COUNTED_LINE` in `da_error_text.py`
  (`failed_counts` keeps its exit text through `_all_ended_in_an_exit`, so a load error does not
  read "code stopped the program"); `da_build_loop._close` reads the last round and, for a build or
  rebuild that did not pass and could not test, says the E1 sentence and skips `add_build_result`.
  Tests: `test_da_g23_badge.py` 3, `test_da_g23_escalation_count.py` 4 (G23-11 uses a real
  `load_error` of type SystemExit with a planned file in the trace, so it ends `done`, not paused).
  Related old tests (build screen, load errors, g21 exit loop, escalation flow, baseline) 68 pass.
  Not built: a layer A failure with no layer B (layer_b None) is still counted, as today.

- Step 7, 18 Dec: old-data tests `tests/test_da_g23_old_data.py` 2 pass (a confirmed request is not
  re-checked and opens; a one-criterion proposal opens and confirms). W15-9 (read from
  `da_test_report.py`): `count_results` leaves out tests that did not run (`not_run`), and
  `report_summary_line` / the report table are built from `layer_b.tests` and `code_tests`. For
  CVDA-2026-0024 the test file stopped at load (SystemExit, `load_error`), so no test ran and
  `code_tests` is None. "Against the code 0/0/0" and an empty Tester's checks table are therefore
  EXPECTED for that request, not a second bug. Not run against the real saved request (not here).

- Step 7 batches (final, before code review): `tests/ops` 691 pass; `test_da_a*` 925 pass, 1 skip;
  `test_da_[b-f]*` 1036 pass, 2 xpass; `test_da_[g-q]*` 1075 pass; batch 5 split in two for time
  (the first full run timed out when run beside the others): `test_da_[r-s]*` 1081 pass, 1 fail
  fixed (`test_da_refine_checks.py` old test expected an unknown field name to be reported; changed
  on spec R3: it is dropped and logged, now 1 problem, re-run 13 pass), `test_da_[t-z]*` +
  `test_d[!a]*` 741 pass. `ruff check .` clean. Smoke check passed.

## Code review
- Round 1: 2 Must fix, both fixed. (1) The senior inbox page (`da_inbox_page_callbacks._draw`) now
  passes `code_written` to all three render calls; test added in `test_da_g23_badge.py`.
  (2) `all_could_not_test` counts a load error as "could not test" only when no test has a real
  pass/fail/error result, so a tear-down stand-in after tests that ran still counts (E2); test added.
  Should fix taken: Approach decisions numbered DD-1.. on their own (Understand ones read
  "Understand decision n"), result read from the choice only; apostrophe inside a word no longer
  opens an output quote (new `_RESULT_QUOTE`). Re-ran: G23 files, approach, rule conflicts, senior,
  inbox browser, understand, build screen: all pass; ruff clean.
  Not done (known gaps for the PR body): the pair-card for an AI LOGIC conflict has no "Use the
  suggested wording"; a then-only "Change AC-n to:" still goes to the AI; U5 shows only after Accept
  is pressed; no end-to-end test for "My edit is right" (G23-7) or the exit, fail, fail sequence
  (G23-11); old-data row 1 uses a record that raises no U1 conflict; U5 also blocks requests
  already waiting at Approach. Round 2 not started (cap is 3).
- Round 2 gap work (18 Dec, SO-4): (1) the pair-card now offers "Use the suggested wording" when
  the AI gave one (`_pair_question`). (2) A then-only "Change AC-n to: <result>" is read by plain
  code (`typed_criterion_ops`), the AI is skipped. (3) U5: `_proposal_text(version, record)` adds the
  clash sentence when the approach is proposed, settled or changed, before Accept. (4) End-to-end
  "My edit is right": `test_g23_7_my_edit_is_right_end_to_end...` (3 broken criteria, one v2).
  (5) Old-data row 1 now uses a record U1 would flag (`unlisted_value`) and it still opens with 0
  questions. (6) U5 also blocking requests already waiting at Approach: needs Gian, issue #175
  (code stays as Option A, blocking, until answered).
  NOT done: the end-to-end exit, fail, fail sequence (G23-11). A first build that stops at load
  time is never written to his folder, and Refine (the only way to a second build) needs written
  code, so a multi-build test cannot be driven without a new test harness. The first build (count
  stays 0) and the real-failure count (E2) are each tested end to end.
- Round 2 review: **0 Must fix.** Should fix taken: a then-only edit is read only when the text is
  one sentence (more text goes to the AI; test added); the two Refine paths
  (`da_refine_approach.py`, `da_refine_revision.py`) now pass the record to `_proposal_text`.
  Should fix not taken: a counting-level G23-11 unit test (same reason as above, the count rule is
  already pinned by `test_g23_11_a_build_that_stopped...` and `test_e2_...`). FYI not taken: only
  the first clash is shown; the pair card can show a wording equal to a result; the U5 test uses
  stand-in objects.
- Final batches (after round 2 fixes): `tests/ops` 691 pass; `test_da_a*` 925 pass, 1 skip;
  `test_da_[b-f]*` 1036 pass, 2 xpass; `test_da_[g-q]*` 1083 pass; `test_da_[r-s]*` 1082 pass;
  `test_da_[t-z]*` + `test_d[!a]*` 741 pass. `ruff check .` clean. Smoke check passed.

- #175 (Gian: Option B, 18 Dec): `decision_conflicts` returns nothing when the approach version has no
  `created_at` or it is before `G23_LIVE_FROM` (19 Dec 2026, `da_approach_checks.py`). Covers Accept
  approach and the proposal sentence. Tests in `test_da_g23_approach_decisions.py` (old, no date,
  new). Risk: a request that reached Approach after the cutoff date but before the merge is checked.
  Batches after: `tests/ops` 691; `test_da_a*` 925 pass, 1 skip; `[b-f]` 1036 pass, 2 xpass;
  `[g-q]` 1086 pass; `[r-s]` 1082 pass; `[t-z]` + `test_d[!a]*` 741 pass. `ruff check .` clean.

## Plan review
- Round 1: 6 Must fix, answered above. Round 2: 1 Must fix left (M4): `BuildState.write_state`
  goes back to `not_written` on a new refine, check run and rebuild close, so it cannot tell
  "code was ever written". Reviewer's suggested source: the append-only `workspace_written` audit
  event (da_build_flow.py:456-460); the builder must first confirm it is logged for every build
  kind that writes files (merge and check runs too). Also from round 2 (Should fix / FYI):
  the sandbox-error part of E1 waits on #165 (no default); the caller of `_close`
  (da_build_loop.py:1415) gets the last run's result for the E1 helper; `INTERPRETER_FIELDS` is read
  as the spec's "summary" fields (named in the PR body).
- Round 3 (the one extra round Gian allowed, only for the M4 change): **0 Must fix, approved.**
  Should fix taken: step 6 touch list also names `src/agents/da_workspace_flow.py`
  (`code_ever_written`, built on `list_audit_events` in `db_tbl_da_audit.py:117` or one count query)
  and `src/layouts/da_developer_assistant_page.py`, where line ~843 (the flag set only from rows
  marked Written while building) is replaced by the helper for every view.
- Plan APPROVED. Step 4 still waits on #164 (needs-gian); E1 sandbox part waits on #165.
