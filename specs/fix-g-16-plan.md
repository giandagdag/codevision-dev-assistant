# Fix G16 plan (spec `specs/fix-g-16.md` v1.1)

Branch `phase-g-fix-16`, cut from `origin/auto/phases-7-10` after Upgrade I (PR #142, merged; the
branch starts from its merge commit, so SO-1 needs no merge). Commit subjects "G16 step N". Runs of at
most 3 steps; each step is committed and pushed to `phase-g-fix-16`. Tests use the `fake` provider only.
No new library, no new table. Part 0 (Z1 to Z5 of G13, word for word) applies.

Screens and flows this touches: spec section of that name (request page chat area, right panel
buttons while questions are open). Admin: none.

Touch-list rule (Z3): the "Touch" column names the files a step changes. Any other file needs one line
of reason under the step in Notes. No renames, moves, tidy-ups or formatting of untouched lines. After
every step (Z4): full pytest in the 5 batches plus R2 (`tests/test_da_g12_every_page_opens.py`) and R3
(`tests/test_da_g12_click_paths_browser.py`). An old test is edited only where the spec changes that
exact behaviour (the modal becomes a card: C1, C7), and Notes names the spec line.

Build on what exists (reuse): `da_question_popup_layout` (all words and ids; `question_modal`,
`reopen_button`, `send_hint`, `box_for`), `da_question_popup_callbacks` (Next/Back/option-box/reopen),
`da_developer_assistant_page_callbacks._with_popup/_show_page`, `da_developer_assistant_page._composer`
and `replace_composer` (swaps the last child of the chat box; the pattern for placing the card),
`da_lock_buttons.off_hint/explain_disabled/lock_buttons` and `da_disabled_reasons` (G13 U1 tooltips),
`da_understand_flow` (`popup_open`, `open_questions` in the view), `da_understand_answers`
(`popup_next/popup_back`), `da_styles` (theme colours), the G15 redraw guard tests, `tests/da_old_shapes.py`.

## Decisions (C7 asks the plan to say which)

- **Card container.** `QUESTION_MODAL_ID` stays the id and becomes the card's `dmc.Paper`. Its `opened`
  output becomes a `style` (`display`) output. A new boolean store is not needed: the card is always
  drawn when questions are open, and `display: none` hides it when `popup_open` is false. This is the
  smaller change.
- **Placement.** The card is placed by a new `place_question_card(page, card)` in the page layout file,
  next to `replace_composer` and in the same style: it takes the last child of the chat box (the
  composer) and wraps it. The composer (with `da-message`'s neighbours `TEXT_ID`, `SEND_ID`, `SKIP_ID`,
  and the reopen button) stays in the tree, because the existing callbacks name those ids; when the
  card shows, the composer's inner controls are hidden by a `display: none` wrapper, and when the card is
  closed the card is hidden and the composer shows. So both are always drawn; one style output toggles.
  (If the ids are in the tree but hidden, no callback loses its input: this is what the Skip button
  already does.)
- **Reopen and Answer later** change only the two `style`s in the browser (no redraw), so a click
  neither re-runs `show_page` nor loses the typed text. Answer later also saves `popup_open = False`
  (small server call, same locked pattern as `perform_popup`) so a redraw does not bring the card back
  on its own. Reopen saves `popup_open = True` the same way.
- **Right panel (C8).** Nothing overlays it: the card is in the chat column, so the Mantine modal
  overlay is simply gone. The typed text and the picked option are kept in a `dcc.Store(id=
  "da-question-draft", storage_type="memory")` written by a client-side callback on
  `QUESTION_OPTIONS_ID.value` and `QUESTION_TEXT_ID.value`, keyed by `QUESTION_KEY_ID`; the card is drawn
  with the draft when the key matches. Tab switches do not redraw the page today (they are client-side
  Tabs), so the draft is the second line of defence (a redraw after a poll).
- **C9 buttons.** `explain_disabled` + `lock_buttons`-style walk over the right panel only, when
  `open_questions > 0`: buttons that move the request on (the same list the G13 busy reasons use:
  Confirm = `UNDERSTAND_PROCEED`, Build, Accept test plan, Dispute, Send disputes) are disabled with the
  new constant `ANSWER_FIRST = "Answer the open questions first"` as their tooltip. Read-only buttons
  (tabs, Show details, downloads, copy) are never in that list.

## Z1 baseline (untouched branch, after the merge)

Counts are written by step 1 (5 batches of the builder rule). Red before any G16 code = stop, open
`needs-gian`.

| Batch | Command | Pass | Fail | Skip |
|---|---|---|---|---|
| 1 | `pytest tests/ops` | | | |
| 2 | `pytest tests/test_da_a*.py` | | | |
| 3 | `pytest tests/test_da_[b-f]*.py` | | | |
| 4 | `pytest tests/test_da_[g-q]*.py` | | | |
| 5 | `pytest tests/test_da_[r-z]*.py tests/test_db_tbl_*.py` | | | |
| R2 | `tests/test_da_g12_every_page_opens.py` | | | |
| R3 | `tests/test_da_g12_click_paths_browser.py` | | | |

## Steps

| # | Step | Touch | Proof |
|---|---|---|---|
| 0 | **Current phase.** CLAUDE.md "Current phase" names Fix G16 (spec, plan, branch, PR into `auto/phases-7-10`), Upgrade I merged (PR #142); stays under 6,000 bytes | `CLAUDE.md` | size test |
| 1 | **Z1 green baseline.** Full pytest in the 5 batches plus R2 and R3 on the untouched branch; write the counts above. No code change | this plan | counts in plan |
| 2 | **Z2 characterisation + old-data rows.** Map G12 Q1 to Q4 and G13 Q1/Q2 (one question at a time, Recommended preselected, Back/Next/Finish, one "Your answers:" message, Send off with the hint, reopen button, "I need help" to the Inbox, G13-12 one Inbox item) and the G15 L4 redraw guard to existing tests; for each gap write a test that passes on the untouched code, in one new file. Old-data row in `tests/da_old_shapes.py`: a request with 3 open questions, question 2 answered, popup closed; checked by one new test | `tests/test_da_g16_pinned.py`, `tests/da_old_shapes.py`, `tests/test_da_g16_old_shapes.py`, this plan | green on untouched source |
| 3 | **C1, C2, C6, C7 the card, drawn in the chat slot.** `question_card` replaces `question_modal` (same ids, same constant words, `dmc.Paper` with border, "Questions" label with count, `display` from `popup_open`); `place_question_card` puts it in the chat box over the composer; `_with_popup` no longer appends a modal; the Reopen callback and the new Answer later button toggle the two styles. Old tests that read `dmc.Modal` / `opened` change only on spec lines C1 and C7 (named in Notes) | `src/layouts/da_question_popup_layout.py`, `src/layouts/da_developer_assistant_page.py` (`place_question_card`), `src/callbacks/screen_callbacks/da_developer_assistant_page_callbacks.py` (`_with_popup`), `src/callbacks/screen_callbacks/da_question_popup_callbacks.py`, `src/agents/da_understand_answers.py` (`set_popup_open`, small), the 5 popup test files named in Notes | G16-1, G16-2, G16-3, G16-4, G16-5 |
| 4 | **C3 buttons and C4 height.** Answer later (left, subtle), Back, Next/Finish; card max height 50% of the chat panel with its own scroll and a sticky footer for the buttons; style constants in `da_styles` (theme colours only) | `src/layouts/da_question_popup_layout.py`, `src/styles/da_styles.py`, tests | G16-6 (Playwright, 1366 x 768, 4 and 9 options) |
| 5 | **C5 keyboard.** Keys 1 to 9 pick an option outside the text box; Enter in the text box does not send; Enter on Next/Finish presses it; focus on the first option on open and on Next/Back. Done as a client-side callback on `QUESTION_KEY_ID` (the existing key store), no new Python | `src/callbacks/screen_callbacks/da_question_popup_callbacks.py` (clientside), tests | G16-7 |
| 6 | **C8 draft kept.** `da-question-draft` store, client-side write, card drawn from the draft when the key matches; tab switches, "Show details" and the PDF download leave the card as it was | `src/layouts/da_question_popup_layout.py`, `src/callbacks/screen_callbacks/da_question_popup_callbacks.py`, tests | G16-11 (Playwright) |
| 7 | **C9 blocked buttons with the reason.** Right-panel step-moving buttons are disabled with "Answer the open questions first" while `open_questions > 0`; read-only buttons and tabs stay on | `src/agents/da_disabled_reasons.py` (`ANSWER_FIRST`), `src/callbacks/screen_callbacks/da_developer_assistant_page_callbacks.py` (`_show_page` call), `src/layouts/da_lock_buttons.py` only if the walk needs a right-panel limit (Notes) | G16-12 |
| 8 | **Redraw guard and Inbox.** Playwright: card open, left alone 20 s, `show_page` once (G16-9); "I need help" plus a rule exception in one round gives one Inbox item (G16-8); AF-2 label scan and G15 L5 colour test green (G16-10) | `tests/test_da_g16_card_browser.py`, `tests/test_da_g16_inbox.py` | G16-8, G16-9, G16-10 |
| 9 | **Docs and screenshots.** Work test added to `docs/build-work-test.md`; screenshots at 1366 and 1920 px in `docs/`; smoke check line if the smoke check lists screens; `CLAUDE.md` current phase says "built, in code review" | `docs/build-work-test.md`, `docs/` images, `src/da_smoke_check.py` only if it lists screens (Notes), `CLAUDE.md` | smoke check output |

Code review starts after step 9 (max 3 rounds, results written below). Z5 question is added to
the reviewer prompt: "Does this change the behaviour of anything this spec does not name?"

## Open questions

None yet.

## Notes

(Filled per step: touch-list additions, named spec lines for edited old tests, cause statements.)

## Code review log

(Filled after step 9.)
