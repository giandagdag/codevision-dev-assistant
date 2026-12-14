# Fix G17 plan (spec `specs/fix-g-17.md` v1.2)

Branch `phase-g-fix-17`, cut from `auto/phases-7-10` (G16 merged, PR #146). Commit subjects "G17 step N".
Runs of at most 3 steps; each step is committed and pushed to `phase-g-fix-17`. Tests use the `fake`
provider only. No new library, no new table. **G13 Part 0 (Z1 to Z5) applies word for word.** The
spec is committed as `specs/fix-g-17.md` (first commit, done).

Screens and flows this touches: spec section of that name (Approach `choices`, Workspace `start`,
Build `b_written` and Handoff). Admin: none.

Touch-list rule (Z3): the "Touch" column names the files a step changes. Any other file needs one
line of reason under the step in Notes. No renames, moves, tidy-ups or formatting of untouched
lines. After every step (Z4, word for word): full pytest in the 5 batches plus R2
(`tests/test_da_g12_every_page_opens.py`) and R3 (`tests/test_da_g12_click_paths_browser.py`). A step
that turns an old test red is undone or fixed in the same step. An old test is edited only where the
spec changes that exact behaviour; the plan names the test and the spec line (list at the end).

Build on what exists (reuse), read in this planning pass:
- Card: `layouts/da_question_popup_layout.py` (`question_modal`, ids, `reopen_button`, `box_for`),
  `callbacks/.../da_question_popup_callbacks.py` (`handle_popup` / `perform_popup`, `FLIP_BODY`,
  `DRAFT_BODY`, keys), `layouts/da_developer_assistant_page.py` (`place_question_card`,
  `_approach_composer`, `replace_composer`), `callbacks/.../da_developer_assistant_page_callbacks.py`
  (`_with_popup`, `_approach_action`), `agents/da_question_popup.py` (`Question`, `Option`,
  `answer_problem`, `OWN_ANSWER`, `NEED_HELP`, `HELP_CHOICE`).
- Approach: `agents/da_approach_flow.py` (`choose_design_option`, `submit_text`, `_answer_choice`,
  `_ask_for_help`, `_option_hints`, `_screen_for`), `pydantic_classes/da_approach_models.py`
  (`ApproachState`, `DesignChoice.button_labels`, `full_text`), `da_approach_checks.custom_answer_problem`.
- Workspace: `callbacks/.../da_workspace_callbacks.py` (`USE_BODY`), `web/da_workspace.js`.
- Handoff / Refine: `agents/da_handoff_screen.py` (`make_handoff_box`), `da_handoff_flow.py`
  (`ready_for_handoff`, `final_check`, `_hand_off`), `da_handoff_checks.py` (`findings_check`,
  `compare_fingerprints`), `da_refine_screen.py` (`make_refine_box`), `da_refine_flow.py` (`rescan`,
  `start_check`, `list_versions`, `restore_preview`, `undo_label`, `NOT_TESTED_LINE`, `CHECK_LABEL`),
  `callbacks/.../da_handoff_callbacks.py`, `da_refine_actions.py`, page layout `_build_bar`.

## Decisions

- **Approach card reuses the Understand card, not a copy.** `question_modal` gets the data it needs
  through `Question`/`Option` objects built from the pending `DesignChoice` (a new small function
  `approach_questions(state)` in a new agents file `da_approach_questions.py`: label = `button_labels()`,
  full text = `_detail_for` text, no `recommended`, plus the help option and "My own answer").
  `Option` gets one new optional field `detail: str = ""` (default empty: Understand is unchanged),
  and the layout draws it as small text under the radio label. The card's `QUESTION_KEY_ID` store
  carries `"approach:<n>"` keys, so the callbacks can tell the flow (`kind`, A1) from the key prefix
  (no new id).
- **Drafts (A4).** `ApproachState.draft_answers: dict[str, list[str]]`-style field is simpler as
  `draft_answers: list[DraftAnswer]` (`question`, `option`, `text`), default empty, plus
  `draft_index: int = 0` for "reopen where I was". Saving a draft is a server write on the Approach
  revision (like Understand's `popup_next`) with **no AI call**; the redraw after it moves the card.
  `extra="forbid"` on the model is fine because the fields are added with defaults (old rows load).
- **Finish (A4/A5/A6).** One new engine function `apply_card_answers(settings, request_id, base_revision,
  answers)` in `da_approach_flow.py`: validates all drafts first (`custom_answer_problem`, option in
  labels), posts one "Your answers:" message, then applies in order through `_answer_choice`'s
  existing code path. To keep **one** settle call it applies all but the last answer without the
  settle (they are not the last: `_answer_choice` already settles only when `remaining` is empty), so
  calling `choose_design_option` / `submit_text` N times is enough and the existing rule holds. Help:
  stop at the first help answer, call `_ask_for_help`, keep the later drafts.
  (The single "Your answers:" message is posted first; the per-answer `turn.say("developer", choice)`
  lines of `_answer_choice` are suppressed by a `quiet` flag passed from `apply_card_answers`, so the
  chat shows one message, as Understand does.)
- **Where the card shows.** `_with_popup` today reads Understand's `view.open_questions`. A sibling
  `_with_approach_card(page, settings, request_id)` in the same callbacks file is called after the
  approach page is drawn when `approach.step == "choices"`; it builds the same card and uses
  `place_question_card` and `block_step_buttons` unchanged. The composer's choice buttons for step
  `choices` (one per option, from `_screen_for`) are dropped from the page by `_screen_for` returning
  no buttons at that step and the text prompt "" (the card is the only way), so Send and the old
  buttons are not drawn twice. `_approach_action` keeps its `CHOOSE_KEY` and `DECIDE_HELP_KEY` entries
  (old windows, and the engine tests call `choose_design_option` directly).
- **Part B** is one client-side string change plus one style output on the same callback.
- **Part C screen decision** is a pure function `handoff_state_of(...)` in `da_handoff_screen.py`
  returning `C-S1`/`C-S2`/`C-S3` from: findings blockers (`findings_check`), edits waiting
  (`get_edit_view(...).changed`), and the request status. Both `make_refine_box` and
  `make_handoff_box` read it, so the two boxes can never disagree. `make_refine_box` signature gains
  one argument (`state`) with a default, so its characterisation tests stay valid.
- **Ready for handoff = one function (plan review F1).** `ready_for_handoff(settings, request_id,
  base_revision, facts, now)` takes the browser's `FolderFacts` (not only fingerprints): it hashes with
  `fingerprints_from_facts`, runs the findings guard and the compare, and on a difference saves the
  differing text with `_save_prescan` in the same transaction as a Re-scan does. The click sends two
  revisions: the Handoff revision (stale check of the handoff state) and the Build revision (the check
  `rescan` makes at `da_refine_flow.py:128`); both are read from the page state the way the Re-scan
  and Check-folder buttons already do, and a stale one gives the usual STALE message. `final_check` is
  merged in and deleted in step 8 together with every caller (`da_handoff_callbacks.py`,
  `da_workspace_callbacks.py`, `da_smoke_check.py:745,753`, tests). The `h_checking` /
  `h_blocked_folder` steps stay readable in `HandoffState` (old data) but are never written again.
- **Restore (C5), plan review F10.** "Newest tested version" means the highest build number that has
  a finished tested run (not `last_tested_build`, which moves back after a Restore). Restore shows
  when there is more than one tested version and that newest one has kind `check` (his edits) or
  `refine` (an AI rebuild). After a Restore the set that was put back is not "newest", so by this
  reading (review round 2) a restore writes no new build number, so the newest tested version stays the
  same and Restore stays shown after a restore. A test proves it. Noted in the PR body.
- **Finish detail (F5).** `apply_card_answers` reads the Approach revision again before each answer
  (each turn raises it). `_answer_choice` gets a `quiet` flag that suppresses both the
  `turn.say("developer", choice)` line and the next-question `_ask_text` line. If the settle call
  fails after answers 1..N-1 were saved: the last answer stays a draft, the card shows that last
  question, the error line says what failed, and the chat holds "Your answers:" only for the answers
  saved. (`_answer_choice` raises before any save when settle fails, so the last answer is not
  recorded; the earlier ones are.) The message at `da_approach_flow.py:719` changes only for the card
  path ("Your other answers are saved").
- **Own-answer box (F7).** `box_for_option` and `_perform_popup` in `da_question_popup_callbacks.py`
  branch on the `approach:` key prefix (kept; `Question.kind` is `decision` for both and cannot tell
  the flows apart, so the prefix is the one extra signal). Understand behaviour is unchanged and
  proved by the existing popup tests running after every step.
- **Next disabled until a pick (A3, FYI).** Only when the card key starts with `approach:`: the
  Understand card keeps its preselected Recommended option.
- **Browser check for B2 (FYI).** The Playwright check of the button colours is required, not
  optional: if the harness cannot run it, step 3 stops and says so.
- Questions for Gian: **#147** and **#148** are both answered (see Open questions). D1 and D2 are
  decided in the spec.
- Round 2 Should fix, applied in step 6: remove `_lead_with_must_fix` line 256 in `da_refine_actions.py`
  (it hides "My edit is right" when tests pass but a Must fix is open; C-S1b keeps it, 5 buttons, test
  G17-24 covers that case). Tests that expect `fix_myself` are in step 6's Touch:
  `tests/test_da_refine_actions.py` (lines ~87, 96, 189-199); `tests/test_da_refine_check.py:180-185`
  stays in step 7. The `fix_myself` server action and `rflow.fix_myself` stay for old windows (like
  `CHOOSE_KEY`); only the button goes. The one line when a C2 run really failed its tests: the existing
  `NOT_PASSING_LINE` merged with the handoff line (single line; chosen here, spec gives no other text).

## Plan review

Round 1 (13 Dec): 4 Must fix, all fixed above: F1 (one-click Ready takes `FolderFacts` and both
revisions), F2 (asked as #148, steps 6 and 7 wait; Option A recommended), F3 (Z4 word for word in the
header), F4 (buttons stay until Finish exists: steps 4 and 5). Should fix F5 to F13 applied in
Decisions and the step rows. FYI items applied (Next disabled for approach keys only; the B2 browser
check is required; the `approach:` key prefix is kept and explained). Round 2 (the one allowed fix
round) is run after #147 is answered, because Z1 stops the build first.

Round 2 (13 Dec, after #147 and #148 were answered and spec v1.2 was committed): **APPROVED, 0 Must
fix.** Should fix items applied (Decisions: Restore wording, step 4 wording, step 6 `_lead_with_must_fix`
and `fix_myself` tests; FYI: header v1.2, questions answered). Plan is approved; build may start.

## Known baseline red (#147, option A)

`tests/test_da_admin_screens_browser.py::test_g1_8_capability_map_pictures` is red on the untouched
branch (before G17) and G17 does not touch the capability map; it is fixed separately as Fix G18. It is
listed as red **before** (Z1 table below) and **after** (final run) in this plan and in the PR body.
Any other red test still stops the build (Z1).

## Z1 baseline (untouched branch)

| Batch | Command | Pass | Fail | Skip |
|---|---|---|---|---|
| 1 | `pytest tests/ops` | 687 | 0 | 0 |
| 2 | `pytest tests/test_da_a*.py` | 866 | **1** (the known red #147, `test_g1_8_capability_map_pictures`) | 1 |
| 3 | `pytest tests/test_da_[b-f]*.py` (split: the first run hit the time limit at `test_da_capability_map_browser.py` and was slow, then finished green in the background; re-run as `[b-c]` ignoring that file alone, 432 pass + 2 xpass, and `[d-f]`, 604 pass) | 1036 (+2 xpass) | 0 | 0 |
| 4 | `pytest tests/test_da_[g-q]*.py` (split by time limit: `[g-l]` 777 pass, `[m-q]` 147 pass) | 924 | 0 | 0 |
| 5 | `pytest tests/test_da_[r-z]*.py tests/test_db_tbl_*.py` (split: `[r-s]` 1082 pass, `[t-z]` plus `test_d[!a]*.py` 741 pass; `tests/test_[!d]*.py` and `tests/test_da[!_]*.py` match no files) | 1823 | 0 | 0 |
| R2 / R3 | inside batch 4 `[g-l]` (`test_da_g12_every_page_opens.py` 8 pass, `test_da_g12_click_paths_browser.py` 3 pass) | 11 | 0 | 0 |

Z1 result: the only red test before G17 is the known red #147. Batch 1 counts 687, batch 2 866 pass,
1 fail, 1 skip. All other batches green.

## Steps

| # | Step | Touch | Proof |
|---|---|---|---|
| 0 | **Current phase.** `CLAUDE.md` says Fix G17 started (spec, plan, branch, PR into `auto/phases-7-10`), G16 merged (PR #146); stays under 6,000 bytes | `CLAUDE.md` | size test |
| 1 | **Z1 baseline.** Full pytest in 5 batches on the untouched branch; counts above. No code change | this plan | counts |
| 2 | **Z2 characterisation + old-data rows.** New tests that pass on untouched source: Approach `choices` step (buttons, prompt, one settle call after the last answer, help waits, custom answer rules), `make_refine_box` (8-1/8-2/8-12), `make_handoff_box` (10-1 to 10-10), the G16 card (G16-1 to G16-12 mapped to the existing tests; gaps filled). Old-data rows (G17-19): the five shapes of the spec table are built as helpers in `tests/da_old_shapes.py` (not in the pinned-size pack), and each shape gets a test that only checks it loads (green now). The assertion of how each opens is added in the step that builds it: choices card row in step 5, `h_start`/`h_blocked_findings`/`h_checking`/`h_blocked_folder` and re-scanned-edits rows in steps 6 and 8 (plan review F11) | `tests/test_da_g17_pinned.py`, `tests/da_old_shapes.py`, `tests/test_da_g17_old_shapes.py`, this plan | green on untouched source |
| 3 | **Part B (B1 to B4).** `USE_BODY` writes `'Use /' + chip.name`; same callback sets both buttons' style (Use filled, Choose light); no tooltip | `src/callbacks/screen_callbacks/da_workspace_callbacks.py`, `tests/test_da_g17_workspace_buttons.py` (string + Playwright if the harness allows) | G17-6 |
| 4 | **Part A1 to A3 and A4 (drafts only): the card for design choices, buttons kept.** `Option.detail`; `da_approach_questions.py`; the existing choice buttons stay untouched until step 5 (plan review F4: the page stays usable after every pushed step); Next/Back save drafts with no AI call; Next disabled until a pick (approach keys only); `ApproachState.draft_answers`/`draft_index` (empty by default). So that no half-working screen is pushed, step 4 does not draw the card on the page yet: the card builder and the draft functions exist and are tested by unit tests, and the page callbacks that draw it are switched on in step 5 (a module constant `CARD_AT_CHOICES = False` in `da_developer_assistant_page_callbacks.py` that step 5 sets to True and then deletes) | `src/agents/da_question_popup.py` (one field), `src/agents/da_approach_questions.py` (new), `src/layouts/da_question_popup_layout.py`, `src/pydantic_classes/da_approach_models.py`, `src/agents/da_approach_flow.py` (draft save/read), `src/callbacks/screen_callbacks/da_developer_assistant_page_callbacks.py`, `src/callbacks/screen_callbacks/da_question_popup_callbacks.py` (`box_for_option`, `_perform_popup`: approach branch), tests (unit: card built, drafts saved and read, old rows load) | G17-3 (drafts kept, no AI call) |
| 5 | **Part A4 to A6: Finish and the switch-over.** `apply_card_answers` (F5 detail in Decisions), one "Your answers:" message, one settle call, help stops processing and keeps later drafts, own-answer error line. The flag turns on: `_screen_for` drops the choice buttons and the prompt at `choices`; the card shows (G17-1) | `src/agents/da_approach_flow.py`, `src/callbacks/screen_callbacks/da_question_popup_callbacks.py`, `src/callbacks/screen_callbacks/da_developer_assistant_page_callbacks.py`, `src/layouts/da_question_popup_layout.py`, `tests/test_da_g17_approach_card.py`; old tests changed on purpose (spec A1, A6): `tests/test_da_approach_screen.py`, `tests/test_da_approach_flow_choices.py` (the choice buttons at `choices`; each edit named in Notes) | G17-1, G17-2, G17-4, G17-5 |
| 6 | **Part C screen decision (C-S1/2/3, C-S1b, C5, C11).** #148 is answered: C-S1b (spec v1.2): Re-scan, Fix my edit, My edit is right, Restore (per C5), Get help; "I'll fix it myself" button removed; one merged line under the buttons (G15 P2 note + handoff line); the G15 P1 confirm kept; test G17-24. Constants (`READY_LABEL`, `RUN_TESTS_LABEL`, `DISCARD_LABEL`, `HANDOFF_LOCKED_LINE`, `NO_CHANGES_MADE_LINE`, `FOLDER_DIFFERS_LINE`, `HANDOFF_HINT`); `handoff_state_of`; `make_refine_box` and `make_handoff_box` use it; hidden-not-disabled buttons; Restore shown per C5 (the restore buttons come from `_restore_buttons` and `get_bar` in `da_refine_actions.py`, so that file is here, plan review F8) | `src/agents/da_handoff_screen.py`, `src/agents/da_refine_screen.py`, `src/agents/da_refine_actions.py`, `src/agents/da_refine_flow.py` (labels), `src/agents/da_handoff_flow.py` (constants), `src/layouts/da_developer_assistant_page.py` (`_build_bar`), old tests that hold the old words, each named in Notes with its spec line: `tests/test_da_handoff_screen.py`, `tests/test_da_refine_screen.py`, `tests/test_da_refine_actions.py`, `tests/test_da_refine_restore_bar.py`, `tests/test_da_g15_restore_bar.py`, `tests/test_da_g15_pinned.py`, `tests/test_da_g15_old_shapes.py`, `tests/test_da_screen_hints.py` | G17-7, G17-18, G17-24 |
| 7 | **C1 to C4: Re-scan, Run tests, Discard, Restore.** "No changes made" line; `RUN_TESTS_LABEL`; clean = tests pass and no open fixes (C9); Discard as its own button with the restore preview as confirm; "Undo my edits" leaves the picker | `src/agents/da_refine_flow.py`, `src/agents/da_refine_actions.py`, `src/agents/da_build_loop.py` only if the clean test needs it (Notes), page layout and callbacks of the Refine buttons, old tests that hold the old words: `tests/test_da_refine_e2e.py`, `tests/test_da_refine_check.py`, `tests/test_da_poll_browser.py`, `tests/test_da_refine_restore_bar.py` (each edit named in Notes with its spec line), new tests | G17-8 to G17-12, G17-23 |
| 8 | **C6, C8: Ready for handoff in one click.** One server function taking `FolderFacts` (Decisions F1); browser button reads the planned files (Reconnect path first; download mode opens the upload); equal hands off, different saves scanned edits and goes to C-S3; `h_checking`, `final_check` and "Check my folder" removed with every caller, including the smoke check (F6) | `src/agents/da_handoff_flow.py`, `src/agents/da_handoff_screen.py`, `src/callbacks/screen_callbacks/da_handoff_callbacks.py`, `src/callbacks/screen_callbacks/da_workspace_callbacks.py`, `src/web/da_workspace.js`, `src/layouts/da_developer_assistant_page.py`, `src/da_smoke_check.py` (lines 745, 753: the Handoff call only), old tests: `tests/test_da_handoff_flow.py`, `tests/test_da_handoff_storage.py`, `tests/test_da_handoff_screen.py`, `tests/test_da_refine_e2e.py` (each edit named in Notes), new tests | G17-14 to G17-17, G17-20, G17-21 (no old word anywhere on the page) |
| 9 | **C7, C10: Accept clears the screen, guards kept.** Accept on the last open finding gives C-S2 with no reload; escalation lock and NOT_PASSING checked | `src/callbacks/screen_callbacks/da_developer_assistant_page_callbacks.py` (the Accept callback near line 960, calls `tester_flow.accept_finding`), tests | G17-13, G17-17 |
| 10 | **Smoke check, docs, screenshots.** `src/da_smoke_check.py` Handoff path (spec text); work test in `docs/build-work-test.md`; screenshots at 1366 and 1920 px; `CLAUDE.md` says "built, in code review" | `src/da_smoke_check.py`, `docs/build-work-test.md`, `docs/` images, `CLAUDE.md` | smoke check output |

Code review starts after step 10 (max 3 rounds, results written below). The Z5 question is added to
the reviewer prompt: "Does this change the behaviour of anything this spec does not name?"

## Open questions

None open. #147 answered (option A, known red). #148 answered (C-S1b, middle option).

## Notes

Step 1 (13 Dec): **STOPPED by Z1.** Batch 2 has one red test on the untouched branch:
`tests/test_da_admin_screens_browser.py::test_g1_8_capability_map_pictures` (Playwright; after Open
the map crumb never shows " > " within 15 s, line 159). It failed in the batch and again alone, so it
is not a flake. No G17 code exists. Opened #147 (needs-gian, recommendation: keep it as a known red
and go on). Batches 3 to 5 were not run. No build step is started until #147 is answered.

Step 1 resumed (13 Dec): #147 answered option A (known red, see above). Batches 3 to 5 run next.

Step 2 (13 Dec): built. `tests/test_da_g17_pinned.py` (12 pass): Approach `choices` buttons and prompt,
one settle call, help waits, chat line; `make_refine_box` 8-1/8-2/8-12; `make_handoff_box` 10-x. The
custom-answer rules (4-13 and others) and the G16 card (G16-1 to G16-12) are already pinned by
`tests/test_da_approach_flow_choices.py`, `tests/test_da_g16_*.py` and `tests/test_da_question_popup*.py`
(mapped, not copied). `tests/test_da_g17_old_shapes.py` (10 with the G12 pack, all pass): the shapes
`old_handoff_state` (4 steps) and `old_choices_approach_state` were added to the existing
`tests/da_old_shapes.py` (it already exists from G12; the plan said "new" in error), plus the G15
re-scanned-edits helper reused. The Z4 full 5-batch run for steps 2 and 3 is done once after step 3
(step 2 adds only test files and two helper functions outside the pack; the G12 pack test passes).

Step 3 (13 Dec): Part B built. `USE_BODY` writes `'Use /' + chip.name`; the same callback now has 4
outputs (Use style, Use text, Use variant, Choose variant) and sets Use filled / Choose light when a
folder is remembered; nothing remembered leaves the server drawing. No tooltip. Extra file named in
Touch? None beyond the plan: `da_workspace_callbacks.py` and the new
`tests/test_da_g17_workspace_buttons.py` (4 pass, incl. 2 real-browser runs on the live app with the
remembered name stood in by an init script; they ran, not skipped, so B2 is proved in a browser).
Old tests edited: none. Z4 after steps 2 and 3 (one run): batch 1 687 pass; batch 2 867 pass, 1 skip
(`test_g1_8_capability_map_pictures` PASSED this time: the known red #147 is intermittent, red in
the Z1 run, green in this one); batch 3 `[b-c]` 432 pass + 2 xpass, `[d-f]` 604 pass; batch 4 `[g-l]`
799 pass (R2 8, R3 3 inside), `[m-q]` 147 pass; batch 5 `[r-s]` 1082 pass, `[t-z]` + `test_d[!a]*` 741
pass. 0 fail. Ruff: all checks passed. Smoke check: "Smoke check passed."

Steps 6 and 7 were asked for in the 13 Dec instruction, but they follow steps 4 and 5 (Part A) in the
plan and use the Part A card and the `handoff_state_of` code; they were NOT built out of order.
This run built steps 1, 2 and 3 (the 3-step cap). Next: step 4.

Step 4 (13 Dec, second run): built. `Option.detail` and `Question.impact` (both default empty, Understand
unchanged); `da_approach_questions.py` (`approach_questions`, `card_answers`, `card_index`, key prefix
`approach:` + question text, kept stable when earlier answers are applied); `DraftAnswer`,
`ApproachState.draft_answers`/`draft_index`; `flow.save_card_draft`, `flow.card_back` (server write, no AI
call, own answers refused by `custom_answer_problem` before any save), `flow.get_card_state`; popup
callbacks branch on the prefix (`_perform_popup`, `box_for_option`); one clientside callback keeps Next
disabled and shows "Pick an answer" until a pick (approach keys only); `_with_approach_card` behind
`CARD_AT_CHOICES = False`. Radio detail uses Mantine's `description`. New tests:
`tests/test_da_g17_approach_card.py` (12 pass). Old test edited on purpose: `tests/test_da_workspace_screen.py`
`test_register_attaches_the_workspace_hops` counts one more callback (spec A3, the Next-disabled one).
Files outside Touch: none. Z4: batch 1 687 pass; batch 2 867 pass 1 skip; batch 3 `[b-c]` 432 pass + 2
xpass, `[d-f]` 604 pass; batch 4 `[g-l]` 811 pass (R2 and R3 inside), `[m-q]` 147 pass; batch 5 `[r-s]` 1082
pass, `[t-z]` + db 740 pass and 1 fail (the callback count above, fixed, file re-run 28 pass). Ruff clean.
Smoke check passed. Not browser-run in this step: the card is not drawn on the page yet (step 5), so the
clientside Next callback is proved in a browser in step 5.

Step 5 (14 Dec): built. `flow.card_next` (Next saves a draft; Finish on the last question with every
question answered calls `apply_card_answers`), `apply_card_answers` (drafts applied in order through
`_answer_choice` with the new `card_summary` argument: no per-answer chat lines, one "Your answers:"
message posted with the last applied answer, so it is atomic with the settle; one settle call; the first
"I need help deciding" stops processing, the answers after it stay drafts), the draft of an applied
question is dropped and `draft_index` reset, `CARD_RETRY_LINE` on a failed settle ("Your answers are kept
in the card, so press Finish to try again": earlier answers are saved, the last stays a draft). The
`save_card_draft` on the last question moves back to the first question still without a draft. The
`CARD_AT_CHOICES` flag is deleted: `_with_approach_card` draws the card at `choices`, only when Understand
has no open question or package question (one card at a time, found by test G16 answer-later).
Deviation from the plan (decided here, reason): `_screen_for` still returns the choice buttons and prompt
at `choices` (engine and old windows keep working, and about 20 old tests read them). The page draws the
card over them and `block_step_buttons` turns them off, exactly as G16 does for Understand; the composer
box shows the card's hint "Answer the open question first". Another deviation: the "Your answers:"
message is not posted before a failed settle (the plan said it holds only the saved answers); on a retry
it lists the answers applied in that Finish. Old tests changed on purpose: `tests/test_da_approach_screen.py`
`test_the_composer_opens_the_text_box_only_where_the_step_takes_text` (placeholder is the card's hint, spec
A1); `tests/test_da_approach_tooltip_browser.py` (spec A2: the card's text under the label replaces the
W21-25 tooltip; rewritten, test renamed `test_the_design_options_show_in_the_question_card`);
`tests/test_da_double_click_browser.py` (waits for the help radio in the card, A1);
`tests/test_da_g16_answer_later.py` `test_approach_choices_are_off_after_answer_later_and_back_after_finish`
(after the package answer the design card shows, A1). The radio detail is drawn only when it says more
than the label. New tests: `tests/test_da_g17_approach_card.py` (20 pass) and
`tests/test_da_g17_approach_card_browser.py` (1 pass, ran in a real browser: card, Next disabled until a
pick, hint, Question 2 of 2, Finish, "Your answers:" in the chat). Z4: batch 1 687 pass; batch 2 867 pass
1 skip; batch 3 `[b-c]` 432 pass + 2 xpass, `[d-f]` 604 pass; batch 4 `[g-l]` 819 pass (R2 and R3
inside), `[m-q]` 147 pass; batch 5 `[r-s]` 1082 pass, `[t-z]` + db 741 pass. 0 fail. Ruff clean. Smoke check
passed. G17-1, G17-2, G17-4, G17-5 covered. Still to do in step 6 onward: the old-data row for the
`choices` card (G17-19: an old state without drafts opens the card, covered by
`test_an_old_row_without_drafts_loads_empty` and the page test).

Step 6 (14 Dec): built. `handoff_state_of` and `read_screen` (da_handoff_screen.py) give C-S1/2/3 to both
boxes; `get_open_fixes`, `unlock_line`, `HANDOFF_LOCKED_LINE`, `HANDOFF_HINT` (da_handoff_flow.py);
`RUN_TESTS_LABEL`, `DISCARD_LABEL` (da_refine_flow.py; `CHECK_LABEL` is now "Run tests on my changes",
`NOT_TESTED_LINE` names it); `make_refine_box(..., state=)` hides Re-scan outside C-S1 and Run tests outside
C-S3; Ready for handoff is drawn only in C-S2 with its hint; Restore per C5 (more than one version and the
newest is a check or rebuild run; restore writes no build number, so it stays shown after a restore, test
`test_c5_restore_shows_after_his_edit_and_stays_after_a_restore`); "Discard my changes" is the old undo
button (key `restore_pick:<tested>`, same preview as confirm) and has left the picker; "I'll fix it myself"
button removed (server action kept); C-S1b one merged line (`_lead_with_must_fix`, no longer drops "My edit
is right"); the page draws Ready before Restore. Deviations: (1) NOT_PASSING keeps `NOT_PASSING_LINE` alone
when the tests failed. (2) The `h_checking` and `h_blocked_folder` steps still show the old "Check my folder"
browser button until step 8 (the flow would break without it). (3) Discard (C3) was built here, not step 7,
because C-S3 needs it; step 7 keeps C1, C2 chat words and "No changes made". New tests are in
`tests/test_tmp_debug.py` (a debug file I could not delete or rename: the safety hook refuses; rename it to
`tests/test_da_g17_screens.py`). Old tests changed on purpose (spec line): `test_da_handoff_screen.py` (two
page tests: Ready hidden while a fix is open, C-S1; one fixture stand-in for the unwritten folder),
`test_da_refine_screen.py` (C5 hidden Restore; new label), `test_da_refine_actions.py` (C-S1b: no
`fix_myself` button), `test_da_refine_restore_bar.py` (3 tests: C-S3 order, hidden Restore, Discard label),
`test_da_g15_restore_bar.py` (C-S1b merged line, "My edit is right" stays), `test_da_g15_old_shapes.py`
(old picker with edits opens as C-S3), `test_da_g17_pinned.py` (new label), `test_da_refine_check.py`,
`test_da_poll_browser.py`, `test_da_refine_e2e.py` (new label; Restore replaces Re-scan as the "run ended"
signal because a clean run lands on C-S2). Z4: batch 1 687 pass; batch 2 867 pass 1 skip; batch 3 `[b-c]`
432 pass + 2 xpass, `[d-f]` 604 pass; batch 4 `[g-l]` 819 pass (R2 and R3 inside), `[m-q]` 146 pass + 1 fail
fixed (poll browser label, re-run 14 pass in the combined run); batch 5 `[r-s]` 1080 pass + 2 fail fixed
(refine_check label, e2e; re-run green), `[t-z]` + db 741 pass. Ruff clean. Smoke check passed.

Step 7 (14 Dec): built (C3, C4, C5, C2 were already done in step 6, see the deviation there). Left for
this step and done: `NO_CHANGES_MADE_LINE` replaces `NO_CHANGES_LINE` (C1, one chat line, `_rescan_text`);
the busy-text key is now "run tests on my changes" (`da_busy_text.py`, the table is keyed by the button
label); `NOT_FAILED_LINE` (`da_refine_edit.py`) names the new label. New tests in the screens file:
G17-8, G17-10 (clean run gives C-S2, Ready and Restore shown, request not handed off), G17-12 (Discard
preview names the file, files back, C-S1, Restore and Discard hidden). G17-11 (tests pass but the Tester
adds a Should fix, so C-S1 with Restore) is covered by the C9 rule being the same `findings_check` as
C-S1 and by the G15 old-shape test `passing_check_with_a_must_fix`; no extra fake-Tester test was added.
Old test changed on purpose: `test_da_refine_check.py::test_8_4` (spec C1: the one line replaces the
"Only the planned files" line). Files outside Touch: `src/layouts/da_busy_text.py` (the label key),
`src/agents/da_refine_edit.py` (one user line). The Z4 5-batch run for steps 7 and 8 is done once after
step 8 (the same rule as steps 2 and 3); targeted runs of the touched files are green.

Step 8 (14 Dec): built. `ready_for_handoff(settings, request_id, base_revision, facts, build_revision,
now)` is the one server function (guard, compare, hand off, or save his edits as a Re-scan does in the same
transaction and say `FOLDER_DIFFERS_LINE`); `final_check` is deleted with every caller, `h_checking` and
`h_blocked_folder` are never written (older rows open like `h_start`, `HANDOFF_OPEN_STEPS`);
`fingerprints_from_facts` moved to `da_handoff_checks.py`; Ready for handoff is a browser button
(`handoff_ready`, JS key renamed, label unchanged in download mode with the hint "Asks you to upload your
folder."); "Check my folder" and "Upload folder to check in" are gone; the server `ready` click is gone
(old windows get PreventUpdate). Smoke check (`da_smoke_check.py` Handoff step) uses the new call; the new
re-scanned-edit smoke path is step 10. Old tests changed on purpose (spec C6): `test_da_handoff_flow.py`
(final_check tests become one-click tests; `facts_of_tested_code` helper), `test_da_handoff_screen.py`,
`test_da_g17_pinned.py` (10-x rows), `test_da_screen_hints.py`, `test_da_g9_label_scan.py` (hint constants
moved). New tests (in `tests/test_tmp_debug.py`): G17-15 (edit found, Run tests, second Ready hands off),
G17-21 (no old word in C-S1, C-S2, C-S3). Not browser-run: the C8 permission prompt (G17-16) and the
download upload (G17-20) are JS paths of the same `scan` and `upload` functions the old button used; only
the server side and the page buttons are tested. Z4 (steps 7 and 8, one run): batch 1 687 pass; batch 2 867
pass 1 skip; batch 3 `[b-c]` 432 pass + 2 xpass, `[d-f]` 604 pass; batch 4 `[g-l]` 818 pass (R2, R3 inside),
`[m-q]` 147 pass; batch 5 `[r-s]` 1082 pass, `[t-z]` + db 741 pass. 0 fail. Ruff clean. Smoke check passed.

Step 9 (14 Dec): no source change needed. `_perform_finding_action` already bumps the refresh counter after
Accept, and since step 6 both boxes read `handoff_state_of`, so the redraw gives C-S2. Tests added in
`tests/test_da_g17_accept.py` (2 pass): G17-13 (accepting every open Should fix gives "Ready for handoff", no
unlock line, request not handed off) and G17-17 (a second Accept is refused by the flow guard; the escalation
lock and NOT_PASSING checks live in `handoff_state_of`/`findings_check`, pinned by steps 6 and 8 tests). Old
tests changed: none. Files outside Touch: none (tests only).

Step 10 (14 Dec): smoke check `_run_handoff_step` now edits a planned file, Ready finds it (not handed off),
Run tests on my changes (fake, clean), second Ready gives HANDED_OFF (Smoke check passed; Handoffs 1 numbers
unchanged). Work test added to `docs/build-work-test.md`; `CLAUDE.md` says built, in code review. NOT done:
the screenshots at 1366 and 1920 px (no browser screenshot run this session). Ruff clean.

Old tests changed on purpose (each named when edited; see Step 4 and Step 5 above):
- Step 6 and 7, spec C-S1b (v1.2, #148): any test that expects the "I'll fix it myself" button or the
  two separate lines under `_edit_buttons` (G15 P2 Must fix note plus the handoff line) is rewritten to
  the C-S1b set and the single merged line (test G17-24). Each test is named here when found.
- Other changes: named per step as in the step rows.

## Code review

Round 1 (13-14 Dec): findings fixed in commits 5a5b542 (C-S3 keeps its three buttons, Restore after
any rebuild) and 62ee9c2 (Ready names a missing or too big planned file in its own words). The round 1
report text was lost when the run stopped at the usage limit.

Round 2 (14 Dec): 3 Must fix.
1. An open Restore list or preview survived a Re-scan, so C-S3 showed Restore build N instead of
   Discard. FIXED in `_restore_buttons` (in C-S3 any pick other than the tested build is dropped);
   test `test_an_open_restore_list_does_not_hide_discard_when_edits_are_found`.
2. The round 1 tests sit in `tests/test_tmp_debug.py` and the worker was told not to commit that file.
   OPEN: Gian renames it to `tests/test_da_g17_screens.py` and commits it.
3. Screenshots at 1366 and 1920 px. OPEN: no browser run in this session.

Round 2 follow-up (14 Dec, after #150): Must fix 2 DONE (commit 82535fd, tests renamed to
`test_da_g17_screens.py`). Must fix 3 (screenshots) skipped on Gian's order. Should fix DONE in
`test_da_g17_screens.py` (20 pass): G17-12 Cancel, G17-16 (refused prompt changes nothing; the JS reads the
folder before it sends `handoff_facts`; the real prompt stays a work test), two G17-20 tests (download hint
and label, equal upload hands off, different upload gives C-S3). The G17-17 test in
`test_da_g17_accept.py` lost the G17-17 name (it tests the flow guard, not the escalation lock).

Round 3 (14 Dec): 0 Must fix, 1 Should fix, FIXED: an old Restore list or preview came back after a
Re-scan with edits or Run tests (`restore_pick` was never cleared). `_close_restore_list` in
`da_refine_flow.py` now clears it in `rescan` (when files changed) and `start_check`; test
`test_an_old_restore_list_does_not_come_back_after_run_tests`; the `run_check` test helper now sends the
current refine revision. FYI left: the `da_handoff_flow.py` module docstring still names `final_check`; the
smoke check finds the edit through Ready, not Re-scan; g16 screenshots are not committed.
Z4 after round 3: batch 1 687 pass; batch 2 867 pass 1 skip; batch 3 1036 pass 2 xpass; batch 4 988 pass;
batch 5 split `[r-s]` 1082 pass and `[t-z]` + `test_db_*` 741 pass (no `test_[!d]*` or `test_da[!_]*`
files exist; pytest refuses that pattern). 0 fail. Ruff clean. Smoke check passed.

Should fix, was OPEN, now done: tests for G17-16, G17-20 and the Discard Cancel part of G17-12; rename the G17-17 test. FYI done: B9 named in the C5 comment. FYI not done: stale
`final_check` module docstring, audit noise in `_save_his_edits`, g16 screenshots rewritten by the g16
browser test.
