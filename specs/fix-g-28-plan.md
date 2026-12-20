# Fix G28 plan: Change the criterion goes back to Understand (before the first build)

Spec: `specs/fix-g-28.md`. Branch `phase-g-fix-28`, cut from `origin/auto/phases-7-10` (G27 is
merged there, PR #190; merging it into the branch was "Already up to date"). PR into
`auto/phases-7-10`. Z1 to Z5 apply. Commit subjects "G28 step N". Stage files by name. No `ops/` or
`.claude/` change. Push with `git push origin phase-g-fix-28` (the branch has no upstream set).

## Check of the spec's impact lists against the code (plan step 1 duty)
Read on 20 Dec at the start of the branch. Three findings change how the spec is built, none
changes what it says:

1. **The "G23 clash card" is not a card.** G23 step 4 only built the block: `_accept`
   (da_approach_flow.py:1002) raises the clash sentence, and `_proposal_text` (:1412) adds it to the
   chat. There is no card and no button. "Change the decision" is the existing "Change something"
   (`CHANGE_OPTION`, :141); at the `review` step it has no button either, the developer types and
   presses Send (`_screen_for`, :1489). So the spec's "Change the decision | stays" is true, and
   the card that holds both buttons is **new UI** in this fix (step 3). The block sentence and
   Accept approach stay as they are.
2. **Understand has no criteria editor.** The editor the spec means is the Refine requirement
   lane: a box that is pre-filled "Change AC-n to: ...", the checkpoint (diff, rule check and gap
   check with the G24 V3 rule, U1 and U2 inside the rule check), and Confirm v2
   (`da_refine_lanes.revise`, `check_record`, `confirm_revision`). Today that lane runs only after
   a build with status REVISION_IN_PROGRESS (`_require_refinable`, da_refine_lanes.py:700).
   Plan: **reuse that lane's functions and saved state** for the clash path, with the request
   status CLARIFICATION_IN_PROGRESS as C2 says, and a new marker on the Refine state. No second
   editor is written.
3. **`ALLOWED_MOVES` is global.** `update_request` (db_tbl_da_requests.py:145) checks every status
   change against it, so adding the three moves there would let every mover use them and C2's "no
   other code path" could not be tested. Plan: the three moves live in a separate table
   `CRITERION_CHANGE_MOVES` in da_models.py. `update_request` gets one new keyword
   `criterion_change=False`; only when it is True does it also accept a move from that table.
   `ALLOWED_MOVES` is not touched, so `tests/test_da_status_moves.py` (which pins it exactly)
   stays green and every other mover refuses the three moves with the normal error.

Unlisted items count as stays. Listed items that do not exist: the clash card and its two buttons
(finding 1, built new); "Versions list (if shown)": exists, `da_refine_screen.get_history`
(:362) lists records and approaches, so the old Approach already shows as an earlier version
(checked in step 6).

## Design
- **Which clash.** A new `decision_clashes(record, approach)` in da_approach_checks.py returns
  `Clash(decision_label, criterion_id, sentence)` items; `decision_conflicts` becomes
  `[c.sentence for c in decision_clashes(...)]`, same text, same #175 date guard. Callers of
  `decision_conflicts`: da_approach_flow.py:1002, :1412, tests/test_da_g23_approach_decisions.py;
  none changes. Only the first clash is used (the spec names one criterion and one decision).
  A clash with an Understand decision ("Understand decision 1") is not offered the button:
  C5 re-asks an Approach decision and Understand decisions are in the record. The card then
  shows only Change the decision. (Stated as a limit in the PR body.)
- **Where it is remembered.** `RefineState` (da_refine_models.py) gets `criterion_change:
  CriterionChange | None = None` with `from_status`, `criterion_id`, `decision_label`,
  `decision_text`, `from_record_version`, `approach_version`. An old saved row reads None.
  Audit rows carry the same facts.
- **The three movers (C2).** `start_criterion_change` (new, `da_criterion_change.py`) is the only
  user of APPROACH_PROPOSED/READY_TO_BUILD to CLARIFICATION. `cancel_criterion_change` (same
  file) moves back to `from_status` with the reverse move; the reverse moves
  CLARIFICATION to APPROACH_PROPOSED and CLARIFICATION to READY_TO_BUILD are **not in
  ALLOWED_MOVES either**, so they are in `CRITERION_CHANGE_MOVES` too (the spec lists three moves;
  C6 needs a way back, so this adds two. Listed in the PR body; same single keyword, same two
  functions). `skip_discover` (same file) is the only user of CONFIRMED_FOR_DISCOVERY to
  DISCOVERY_CONFIRMED.
- **Confirm v2 and Discover (C4).** `confirm_revision` moves READY to CONFIRMED and hands to
  Discover. For a criterion change a new function `confirm_criterion_change` in
  da_criterion_change.py does the same checks and the same record save through the shared
  helpers (`_rule_problems`, `insert_confirmed_record`, `carry_net_forward`), then compares the six
  fields. None changed: `skip_discover`. Any changed: the existing path (Refine step
  `req_discover`, Discover runs). The Refine lane after that (findings, revision approach) is
  **not** used for the skip path; the skip path ends at DISCOVERY_CONFIRMED, where the existing
  Proceed to Approach starts the new Approach (decisions come from step 7).
- **New Approach (C5).** One function `start_criterion_approach`, see "M4" below. It replaces
  the earlier idea of retiring the state and calling `start_approach`, which is not used.

## Steps
1. **Baseline and characterisation (Z1, Z2).** Run the 5 batches, `ruff check .` and the smoke
   check on the untouched branch; write the counts in "Results". Add
   `tests/test_da_g28_baseline.py`: pins `ALLOWED_MOVES` has none of the three moves; pins that
   `update_request` refuses them today; pins `decision_conflicts` text for the Username check
   (DD-2 versus AC-2); pins that the Approach `review` step has Accept approach and Get help and
   no button for Change the criterion; pins that `confirm_revision` always hands to Discover.
   Touch: tests/test_da_g28_baseline.py, this plan. Commit "G28 step 1".
2. **C2 the moves.** `CRITERION_CHANGE_MOVES` in da_models.py, `criterion_change` keyword in
   `update_request`, `check_status_move(old, new, criterion_change=False)`. Test G28-9: for every
   pair (the three spec moves only; the two reverse ones join after #192 item 1 is answered A,
   in step 5) `update_request` without the keyword raises; with it, the move works; any other pair with the keyword still raises; every function in
   `src/agents` that calls `update_request` or `move_to` is listed by a grep test and none passes
   the keyword except da_criterion_change.py. Callers of `check_status_move`:
   db_tbl_da_requests.py:146 (passes the flag), tests/test_da_enhance_models.py:133,
   tests/test_da_status_moves.py:197-200 (default False, stay). Callers of `update_request`: all
   keep the default; none changes. Touch: da_models.py, db_tbl_da_requests.py, new test.
3. **C1 the clash card.** `decision_clashes` (see Design). A function `get_clash_card(settings,
   request_id)` returns None, or the sentence, the criterion id, the decision label and whether
   Change the criterion is allowed. It is allowed only at APPROACH_PROPOSED or READY_TO_BUILD with
   **no build row** (`read_build_state` is None), and when the approach version passes the #175
   date guard. The Approach panel draws the card with the two buttons and the confirm text
   from C1 (page layout and callback; the exact files are read in the step: the Approach panel
   builder in da_developer_assistant_page.py and the approach callbacks). "Change the decision"
   is wired to the existing `_open_change_box`. Tests: G28-1, G28-7, G28-8 (card with a clash and
   no build, card with a build row has no second button, an approach saved before the #175
   date has no card). Touch: da_approach_checks.py, new `da_criterion_change.py` (card part),
   the page and callback files found.
   *Run stops after step 3: next text "builder continue Fix G28 from step 4".*
4. **C3 start.** `start_criterion_change`: confirm text, audit `criterion_change_started`
   (request, criterion, decision, from status), the move to CLARIFICATION with the keyword, the
   Refine state at `req_revise` with the box pre-filled "Change AC-2 to: <text>" and the chat line
   "Back in Understand to change AC-2. Decision DD-2 says <decision text>.". Whether the page opens
   the Refine box under status CLARIFICATION is checked first: if the page picks the panel by
   status REVISION only, the one place that decides it is changed to also look at
   `criterion_change` (read in the step). Test G28-2. Red first is not needed (new code), but each
   test is run before the code to see it fail.
5. **C6 cancel.** `cancel_criterion_change`: back to `from_status`, nothing saved (v1, same
   approach), chat "Change cancelled. Back to your approach.", audit
   `criterion_change_cancelled`, state cleared. The existing Refine Cancel is not used (it moves to
   `from_status` only when status is REVISION). Test G28-6.
6. **C4 confirm v2.** Also here: the `compute_gate` input from M3 (Touch: da_approach_checks.py,
   da_approach_flow.py:1377; direct test callers tests/test_da_approach_checks.py:461 and
   tests/test_da_enhance_approach.py:101 keep the default) and the `_context(latest_approach)`
   keyword from M2 (used from step 4; built in step 4 with its test).
   `confirm_criterion_change` and `skip_discover`; chat lines; audit
   `discover_skipped` (request, v1, v2); the "changed" path hands to the existing Discover step.
   Tests G28-3 (results are the v1 rows, no new `da_discovery_results` rows, U1/U2/rule check ran)
   and G28-4.
   *Run stops after step 6: next text "builder continue Fix G28 from step 7".*
7. **C5 new Approach.** `start_criterion_approach` as in M4, with its own line
   `accepted_approach_version = 0` (the revision path does not reset it; this is new code, with a
   test), the Generator prompt line for the open decision, and the `req_approach` branch in
   da_refine_actions.py. Touch: da_criterion_change.py, da_refine_actions.py, the Generator
   prompt file (found in the step), tests. The U5 check runs on the new one. Test G28-5 plus a
   full path test (G28-1 to G28-5 in one run on the fake AI).
8. **Old data and finish.** Old-data pack row in `tests/da_old_shapes.py` and
   `tests/test_da_g12_old_data.py` style: a request at APPROACH_PROPOSED with a U5 clash saved
   before G28 (G28-10). Full 5 batches, ruff, smoke. Then code review (max 3 rounds), PR body in
   `logs/pr-body-phase-g-fix-28.md`, PR with `chief_tick.py pr`.

## Plan review round 1: answers (6 Must fix, 4 Should fix). Questions to Gian: issue #192
- **M1, two extra moves (WAITING #192 item 1).** The two reverse moves are only built when Gian
  answers A. Steps 2 and 5 wait; step 2 builds the three spec moves now, and the reverse ones
  join `CRITERION_CHANGE_MOVES` after the answer. Answer B changes C6 (spec change by Gian).
- **M5, no card, no editor (WAITING #192 items 3 and 4).** Steps 3 and 4 wait on the answer.
  Step 1 (baseline) and step 2 (the three moves) do not.
- **M3, the build gate (WAITING #192 item 2).** Planned change if A: `compute_gate`
  (da_approach_checks.py:497) gets one more input, `kept_round_covers_request` (bool), read
  by da_approach_flow.py:1377-1385 from the audit `discover_skipped` (v1, v2) of this request and
  round. Check 2 then does not fail on `stale_record` when it is True. Callers of `compute_gate`:
  da_approach_flow.py:765 (passes the default False, no round), :1377 (passes the new value),
  tests that call it directly (grep in step 6, each keeps the default). Test: skip path, then the
  gate shows check 2 passed; a v2 with Discover run again needs no audit.
- **M2, `_context` needs an accepted approach.** `da_refine_lanes._context` (:727) raises when
  `accepted_approach_version` is 0, which is the case at a clash. Change: a new keyword
  `latest_approach=False`; when True it uses the newest saved approach version. Only `revise`
  (:356) passes it, and only when the Refine state has `criterion_change`. Callers of `_context`
  (all keep the default): da_refine_lanes.py:356 (changed), :724 (via `_read_context`, :220 and
  da_refine_explain.py:77), da_refine_bug.py:291, da_refine_describe.py:44. The check
  `check_record` (:489) does not use `_context`. Test: `revise` with no accepted approach and
  `criterion_change` set works; without the marker it still raises.
- **M4, one C5 function for both C4 branches.** `start_revision_approach`
  (da_refine_revision.py:140) makes `version + 1` with `decisions` passed in and `source="revision"`,
  and moves to APPROACH_PROPOSED. C5 reuses that pattern in one function
  `start_criterion_approach` (da_criterion_change.py). Both branches end at it: the skip path
  calls it from DISCOVERY_CONFIRMED; the Discover-again path calls it after Discover's own
  confirm (the Refine steps `req_findings` then `req_approach` call `start_revision_approach`
  today, so for a criterion change the Refine step `req_approach` calls the new function instead,
  chosen by `criterion_change` being set). It passes `decisions = old state decisions minus the
  clashing DD`, keeps `approach_version + 1`, resets `ApproachState` the way
  `start_revision_approach` does (`step`, `pending_choices`, `limit_reason`, `open_item`, and
  `accepted_approach_version = 0` so a new Accept and a new test plan are needed). The clashing
  decision is asked again because it is missing from `decisions`, so the Generator must raise it
  as a design choice; the Generator prompt gets one line telling it that decision is open. A
  test plan row is written by the existing Accept step, so the old test plan stays as the older
  `plan_version` (nothing deleted). `start_approach` (:248) is not used and not changed.
  Callers: da_refine_revision.py:177-179 pattern (untouched), the Refine screen step
  `req_approach` (da_refine_actions.py, found in step 7, one branch added).
- **M6, callers named.** Step 3: the Approach panel is `da_approach_panel.approach_panel`
  (da_approach_panel.py:58) fed by `get_approach_view` (da_approach_flow.py:737, view built at
  :776 from `_screen_for`, :1462). New field `ApproachView.clash` (default None); callers of
  `get_approach_view` read other fields and are unchanged (da_developer_assistant_page_callbacks.py
  :627, :670, :767, :908, :1069; da_inbox_page_callbacks.py:198; da_smoke_check.py:911). The two
  buttons route through `_approach_action` (callbacks :1062). Step 4 (panel picker): found by
  reading `_approach_bar` (da_developer_assistant_page.py:1201) and the callbacks at :627 and
  :670, written in the plan before code. `RefineState` field: its own step, below.
  `RefineState` callers that read or save it: db_tbl_da_refine.py:162 and :173,
  da_build_loop.py:444, :1600, :1637, da_refine_actions.py:188, da_refine_approach.py:93-144,
  da_refine_flow.py:154-156, da_refine_hooks.py:70, :90, :115, :190. A new field with a default
  changes none of them; step 4a proves it with a test that loads a saved state without the
  field.
- **S, `update_request` callers (Should fix).** The default keyword leaves all 19 call sites
  unchanged; a grep test in step 2 lists the files that pass `criterion_change=True` (only
  da_criterion_change.py) and fails when another appears.
- **S, state reset (Should fix).** Both cancel (step 5) and the end of C5 (step 7) set the
  Refine step back to `start` and `criterion_change` to None. A test runs a normal Refine after
  a build once the change was cancelled, and after it was confirmed.
- **S, box text (Should fix).** The pre-filled "Change AC-2 to: <text>" is saved as
  `pending_feedback`; the developer's edited text replaces it (the box is the only input, as in
  Refine's req_revise). `revise` reads `pending_feedback` plus a correction as today, so the
  editing rule stays the lane's own.
- **S, Understand decision (Should fix).** Now question 4 in #192.
- **Step 4a (new).** `RefineState.criterion_change` field and `CriterionChange` model in
  da_refine_models.py; test: a state saved without the field loads with None; nothing else.
  Commit "G28 step 4" together with step 4 (same commit, tests in the same file) to keep the
  count of steps at 8.
- FYI: READY_TO_BUILD with a clash is almost unreachable (the accept block stops it); the status
  check stays, and the test for it builds the state by hand.

## Known risks (said now)
- Step 4 depends on how the page picks the Refine panel. If it cannot show the lane under
  CLARIFICATION without a change to the Understand screen beyond the spec's list, I stop and write
  it in the plan (stop rule), not guess.
- C4 compares six fields; "functions in scope" are saved on the record as `functions_in_scope`
  (checked in step 6).

## Results
- Plan review: round 1 six Must fix (answered, issue #192 opened), round 2 approved (0 Must fix).
- Step 1 baseline on the untouched branch, 20 Dec: batch 1 `tests/ops` 727 pass; batch 2
  `test_da_a*` 925 pass, 1 skip; batch 3 `test_da_[b-f]*` 1036 pass, 2 xpass; batch 4
  `test_da_[g-q]*` 1188 pass; batch 5 `test_da_[r-z]*` + `test_d[!a]*` 1823 pass (the patterns
  `test_[!d]*` and `test_da[!_]*` match no files, so pytest refused them; left out). Ruff clean.
  Smoke check passed (42 items).
- #192 ANSWERED Option A on all four (Gian, 20 Dec 12:17): the two reverse moves are built in step
  5, the gate input in step 6, the new card and the Refine box as editor in steps 3 and 4, and
  an Understand-decision clash shows only Change the decision (built in step 3).
- Step 3 (C1, the clash card), as built: the "card" is the Approach button bar (note + buttons), the
  place every Approach button already lives; no new layout file. `Clash` model and
  `ApproachView.clash` / `can_change_criterion` (da_approach_models.py), `decision_clashes` (da_approach_checks.py;
  `decision_conflicts` is built on it, same text), `_clash_offer`, `request_change_decision`,
  `ask_criterion_change`, `cancel_criterion_question` and the new step `criterion_confirm`
  (da_approach_flow.py), three keys in `_approach_action` (callbacks) and one note line
  (da_developer_assistant_page.py). The confirm is a step with a Cancel button now; "Go back to
  Understand" is added in step 4 with its action. `tests/test_da_g28_card.py` 12 pass (G28-1,
  G28-7, G28-8, Understand-decision clash, status limits, Cancel). Approach, G23, G28 and page
  tests: 439 pass. Ruff clean.
- Step 2 (C2, the three moves): `CRITERION_CHANGE_MOVES` (da_models.py), `check_status_move(...,
  criterion_change=False)`, `update_request(..., criterion_change=False)`. `tests/test_da_g28_moves.py`
  4 tests (6 cases) pass with status, requests and enhance-model tests: 399 pass. The test that only
  `da_criterion_change.py` may pass the keyword needs that file to exist; it is checked from step 4.
  The two reverse moves wait on #192 item 1. Ruff clean.
- Step 4 (C3 start), as built: `start_criterion_change` (da_criterion_change.py; reads the clash with
  `_clash_offer`, moves to CLARIFICATION with the flag, audit `criterion_change_started`, chat line).
  Marker class is `CriterionChangeMark` (the name `CriterionChange` was already a diff item) on
  `RefineState.criterion_change`. The page: `_draw_page` draws the Discover workspace with the Refine
  bar when status is CLARIFICATION and the marker is set (`_changing_criterion`); `get_refine_bar`
  has `_criterion_change_bar` (no build needed); `RefineBox.prefill` and the Discover composer show
  the pre-filled "Change AC-n to: ..." text and Send. `_context(latest_approach=True)` from `revise`.
  The marker holds the prefill; `pending_feedback` stays empty so the edited text is the only input
  (a small change from the plan's "saved as pending_feedback"). "Go back to Understand" button added.
  Tests `tests/test_da_g28_start.py`.
- Step 5 (C6 cancel): `cancel_criterion_change`, button `cancel_change` "Cancel the change", the two
  reverse moves in `CRITERION_CHANGE_MOVES` (five moves in all, `test_da_g28_moves.py` updated).
- Step 6 (C4): `confirm_revision` is reused for the v2 save and its checks (U1/U2, rule check, gap
  check inside `_rule_problems`); its chat line promises no search when `criterion_change` is set.
  `skip_discover_if_unchanged` compares the six fields; none changed: DISCOVERY_CONFIRMED (the one
  use of that move), audit `discover_skipped` (from_version, to_version), refine step
  `req_approach`. Any changed: chat line, the existing Discover chain runs. Gate: `compute_gate(...,
  kept_round_covers_request)`, read by `_gate` through `discover_skip_covers` (db_tbl_da_audit.py).
  Plan change: no separate `confirm_criterion_change` function (reuse is smaller). Known gap until
  step 7: after the skip, Proceed to Approach refuses (an approach state exists); step 7 calls
  `start_criterion_approach` from the `req_approach` step. Tests in `test_da_g28_start.py` 11 pass;
  approach, gate, refine tests 156 pass. Ruff clean.
- Step 7 (C5), as built: no separate `start_criterion_approach`; `start_revision_approach`
  (da_refine_revision.py) gets one branch on `refine.criterion_change`, which both Discover paths
  already reach (skip: `rev_approach`; Discover again: `_findings_ok`). With the marker it drops the
  clashing DD from the kept decisions (state and Generator context), adds one "open design decision"
  line to the change text (no prompt file change), sets `accepted_approach_version = 0`, and clears the
  marker. Found by the test: `start_criterion_change` never opened a refines row, so the revision
  plan could not be read ("no changed record to plan from"). It now inserts the row (not counting
  against `refine_count`), and `cancel_criterion_change` closes it as `cancelled`. Test
  `test_the_new_approach_needs_a_new_accept_and_clears_the_marker` (G28-5); G28, card, moves and
  revision tests 46 pass; ruff clean. The full path test and the Discover-again path through
  `_findings_ok` are not yet tested end to end (step 8).
- Step 8 (old data, G28-10): `tests/test_da_g28_old_data.py` 1 pass (a pre-G28 refine state row
  without `criterion_change` reads back as None; the card shows; the change starts). Not added to
  the shared pack (its row needs a hand-made clash world, which the pack cannot build).
  Full batches after step 8, 20 Dec: batch 1 727 pass; batch 2 925 pass, 1 skip; batch 3 hit the
  time limit, so it was split: `[b-d]` 691 pass, 2 xpass; `[e-f]` 345 pass. Batch 4 split `[g-m]`
  1110 pass and `[n-q]` 116 pass. Batch 5 (`[r-z]` + `test_d[!a]*`) hit the time limit at 88% (all
  passing so far); it finished: 1823 pass, 0 fail. Ruff clean. Smoke check passed (42 items).
- Code review round 1 (20 Dec): 2 Must fix. (1) Dead end on screen after Confirm v2: no build row, so
  the Refine bar was empty. Fixed: `_confirm_v2` chains `start_revision_approach` after the skip
  (the status is now APPROACH_PROPOSED with a new Approach, not DISCOVERY_CONFIRMED); `get_refine_bar`
  shows the findings and approach steps when the marker is set and there is no build. New tests in
  `test_da_g28_start.py` (bar at each step, old Approach version kept). (2) Batch 5 count: added
  above (1823). Refine, G23, G24 and G28 tests after the fix: 391 pass. Ruff clean.
  Red first: no run was made before the fix; the reviewer read that the new tests cannot pass on the
  old code (status stayed DISCOVERY_CONFIRMED, and the bar returned an empty `RefineBox` with no build).
  Round 2: PASS, 0 Must fix. Its 3 Should fix done: the `req_approach` bar case is tested, the
  test is renamed, and this line.
  Not done from the round 1 Should fix list: one test walking G28-1..5 from the buttons; U1/U2 assert on v2
  (the rule check is shared code with the Refine lane, tested there); state-reset test after a
  cancel then a normal Refine; the old-data row is a separate test, not in the shared pack (stated
  above). FYI not done: DD-n matched over `snap.state.decisions` vs `approach.decisions` (the same
  accepted list in practice).
- Step 1 characterisation `tests/test_da_g28_baseline.py`: 5 pass (three moves refused, DD-2 vs
  AC-2 text, review step buttons). The "confirm_revision always hands to Discover" pin was left
  out: it needs a whole Refine run and step 6 tests it from the other side.
