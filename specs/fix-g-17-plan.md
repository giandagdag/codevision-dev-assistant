# Fix G17 plan (spec `specs/fix-g-17.md` v1.1)

Branch `phase-g-fix-17`, cut from `auto/phases-7-10` (G16 merged, PR #146). Commit subjects "G17 step N".
Runs of at most 3 steps; each step is committed and pushed to `phase-g-fix-17`. Tests use the `fake`
provider only. No new library, no new table. **G13 Part 0 (Z1 to Z5) applies word for word.** The
spec is committed as `specs/fix-g-17.md` (first commit, done).

Screens and flows this touches: spec section of that name (Approach `choices`, Workspace `start`,
Build `b_written` and Handoff). Admin: none.

Touch-list rule (Z3): the "Touch" column names the files a step changes. Any other file needs one
line of reason under the step in Notes. No renames, moves, tidy-ups or formatting of untouched
lines. After every step (Z4): the tests of the touched area plus R2 (`tests/test_da_g12_every_page_opens.py`)
and R3 (`tests/test_da_g12_click_paths_browser.py`); the full 5 batches before code review.
An old test is edited only where the spec changes that exact behaviour; Notes names the spec line.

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
- **Ready for handoff = one function.** `ready_for_handoff` and `final_check` become
  `ready_for_handoff(settings, request_id, base_revision, fingerprints, now)`; the old
  `final_check` name stays as a thin alias only until the old callers are moved in the same step
  (then deleted, no dead code). The `h_checking` / `h_blocked_folder` steps stay readable in
  `HandoffState` (old data) but are never written again.
- **Restore (C5)** needs "the newest tested version came from his edits or an AI rebuild": read from
  the existing `list_versions` rows (`VersionRow`) kind, plus the count of tested versions.
- Questions for Gian: none now. Open decisions D1 and D2 are decided in the spec.

## Plan review

Round 1 and 2: written below after the reviewer runs.

## Z1 baseline (untouched branch)

| Batch | Command | Pass | Fail | Skip |
|---|---|---|---|---|
| 1 | `pytest tests/ops` | | | |
| 2 | `pytest tests/test_da_a*.py` | | | |
| 3 | `pytest tests/test_da_[b-f]*.py` | | | |
| 4 | `pytest tests/test_da_[g-q]*.py` | | | |
| 5 | `pytest tests/test_da_[r-z]*.py tests/test_db_tbl_*.py` | | | |
| R2 / R3 | inside batch 4 | | | |

## Steps

| # | Step | Touch | Proof |
|---|---|---|---|
| 0 | **Current phase.** `CLAUDE.md` says Fix G17 started (spec, plan, branch, PR into `auto/phases-7-10`), G16 merged (PR #146); stays under 6,000 bytes | `CLAUDE.md` | size test |
| 1 | **Z1 baseline.** Full pytest in 5 batches on the untouched branch; counts above. No code change | this plan | counts |
| 2 | **Z2 characterisation + old-data rows.** New tests that pass on untouched source: Approach `choices` step (buttons, prompt, one settle call after the last answer, help waits, custom answer rules), `make_refine_box` (8-1/8-2/8-12), `make_handoff_box` (10-1 to 10-10), the G16 card (G16-1 to G16-12 mapped to the existing tests; gaps filled). Old-data rows: one per line of the spec table (G17-19) as helpers in `tests/da_old_shapes.py` (not in the pinned-size pack) | `tests/test_da_g17_pinned.py`, `tests/da_old_shapes.py`, `tests/test_da_g17_old_shapes.py`, this plan | green on untouched source |
| 3 | **Part B (B1 to B4).** `USE_BODY` writes `'Use /' + chip.name`; same callback sets both buttons' style (Use filled, Choose light); no tooltip | `src/callbacks/screen_callbacks/da_workspace_callbacks.py`, `tests/test_da_g17_workspace_buttons.py` (string + Playwright if the harness allows) | G17-6 |
| 4 | **Part A1 to A3: the card for design choices.** `Option.detail`; `da_approach_questions.py`; card drawn at `choices`; `_screen_for` drops the buttons/prompt at `choices`; Next/Finish disabled until a pick; "Pick an answer" hint; `ApproachState.draft_answers`/`draft_index` (empty by default) | `src/agents/da_question_popup.py` (one field), `src/agents/da_approach_questions.py` (new), `src/layouts/da_question_popup_layout.py`, `src/pydantic_classes/da_approach_models.py`, `src/agents/da_approach_flow.py` (`_screen_for`, draft save/read), `src/callbacks/screen_callbacks/da_developer_assistant_page_callbacks.py`, `src/callbacks/screen_callbacks/da_question_popup_callbacks.py` (Next/Back branch), old tests of the choices buttons (named in Notes) | G17-1, G17-3 |
| 5 | **Part A4 to A6: Finish.** `apply_card_answers`, one "Your answers:" message, one settle call, help stops processing and keeps later drafts, own-answer error line, no AI call on Next/Back | `src/agents/da_approach_flow.py`, `src/callbacks/screen_callbacks/da_question_popup_callbacks.py`, `tests/test_da_g17_approach_card.py` | G17-2, G17-4, G17-5 |
| 6 | **Part C screen decision (C-S1/2/3, C5, C11).** Constants (`READY_LABEL`, `RUN_TESTS_LABEL`, `DISCARD_LABEL`, `HANDOFF_LOCKED_LINE`, `NO_CHANGES_MADE_LINE`, `FOLDER_DIFFERS_LINE`, `HANDOFF_HINT`); `handoff_state_of`; `make_refine_box` and `make_handoff_box` use it; hidden-not-disabled buttons; Restore shown per C5 | `src/agents/da_handoff_screen.py`, `src/agents/da_refine_screen.py`, `src/agents/da_refine_flow.py` (labels), `src/agents/da_handoff_flow.py` (constants), `src/layouts/da_developer_assistant_page.py` (`_build_bar`), characterisation tests that read old words (named in Notes) | G17-7, G17-18, G17-21 |
| 7 | **C1 to C4: Re-scan, Run tests, Discard, Restore.** "No changes made" line; `RUN_TESTS_LABEL`; clean = tests pass and no open fixes (C9); Discard as its own button with the restore preview as confirm; "Undo my edits" leaves the picker | `src/agents/da_refine_flow.py`, `src/agents/da_refine_actions.py`, `src/agents/da_build_loop.py` only if the clean test needs it (Notes), page layout and callbacks of the Refine buttons, tests | G17-8 to G17-12, G17-23 |
| 8 | **C6, C8: Ready for handoff in one click.** One server function; browser button reads the planned files (Reconnect path first; download mode opens the upload); equal hands off, different saves scanned edits and goes to C-S3; `h_checking` and "Check my folder" removed | `src/agents/da_handoff_flow.py`, `src/agents/da_handoff_screen.py`, `src/callbacks/screen_callbacks/da_handoff_callbacks.py`, `src/callbacks/screen_callbacks/da_workspace_callbacks.py`, `src/web/da_workspace.js`, page layout, tests | G17-14 to G17-17, G17-20 |
| 9 | **C7, C10: Accept clears the screen, guards kept.** Accept on the last open finding gives C-S2 with no reload; escalation lock and NOT_PASSING checked | `src/callbacks/screen_callbacks/` Tests-tab accept callback (found in step, Notes), tests | G17-13, G17-17 |
| 10 | **Smoke check, docs, screenshots.** `src/da_smoke_check.py` Handoff path (spec text); work test in `docs/build-work-test.md`; screenshots at 1366 and 1920 px; `CLAUDE.md` says "built, in code review" | `src/da_smoke_check.py`, `docs/build-work-test.md`, `docs/` images, `CLAUDE.md` | smoke check output |

Code review starts after step 10 (max 3 rounds, results written below). The Z5 question is added to
the reviewer prompt: "Does this change the behaviour of anything this spec does not name?"

## Open questions

None yet.

## Notes

(Step notes are added below as each step is built.)
