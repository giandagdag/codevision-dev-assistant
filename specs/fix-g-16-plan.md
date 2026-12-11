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
- **Reopen and Answer later are browser-only (plan review Must fix 1).** They change only the two
  `style`s in the browser, exactly as closing the modal works today: no server save, so the request
  revision in `STATE_ID` stays right and the next Next/Back passes the revision check
  (`da_understand_flow._load_session`). No `set_popup_open`, no change to `da_understand_answers`.
  Consequence, said plainly: if the page is redrawn from the server while the card is folded away, the
  card comes back (as the modal did). A test pins this (G16-3: Answer later, Reopen, then Next must
  succeed with no "changed elsewhere" error).
- **Both composers (plan review Must fix 2).** The K3 package question also shows on the Approach/build
  screen (`_with_popup` at `da_developer_assistant_page_callbacks.py:605`, composer
  `_approach_composer`, `da_developer_assistant_page.py:805`). That composer has no reopen button and
  no Send hint today, because the modal could only be closed by the X and a redraw brought it back.
  Step 3 adds the reopen button and the Send hint there too (same `reopen_button`/`send_hint`), and a
  test draws the package question card on that screen. `place_question_card` is written against the
  shape both screens share (grid -> chat box -> last child); a page of another shape is returned
  unchanged, as `replace_composer` does.
- **Name kept (plan review Should fix).** `question_modal` keeps its name (Z3: no renames) and returns
  a `dmc.Paper` with `style` instead of a `dmc.Modal` with `opened`; the `opened` argument becomes
  `shown`. The old tests that call it change only where they read `opened`/Modal (spec lines C1, C7).
- **Chat lock order.** `_show_page` calls `replace_composer` when an escalation locks the chat. The
  modal used to sit outside the chat box and survive that. To keep this (Z5), the card is placed after
  the lock swap: `place_question_card` wraps whatever the chat box's last child is at that time, so
  card and waiting line both show. Pinned by a test (locked chat with open questions).
- **`da-message` (plan review Should fix).** C1 calls the message box `da-message`; in the code that
  id is `MESSAGE_ID`, the red error line under the chat, and the text box is `TEXT_ID = "da-text"`.
  The plan reads C1 as `da-text` plus Send `da-send`, and `MESSAGE_ID` stays visible under the card so
  errors still show. This is the obvious reading, not a question for Gian; named here and in the PR.
- **Right panel (C8).** Nothing overlays it: the card is in the chat column, so the Mantine modal
  overlay is simply gone. The right panel tabs are browser-side Tabs, so a tab switch does not redraw
  the page. For a redraw (a poll), one client-side callback keeps the draft: it has `QUESTION_KEY_ID`
  data and the options/text values as Inputs and writes the same two values as Outputs plus a
  `dcc.Store("da-question-draft", storage_type="memory")`. It writes the draft when the user changes a
  value, and when the key changes (a new card is drawn) it restores the draft only if the stored key
  is the same. One callback, so Dash allows an id as Input and Output together; step 6 proves this in
  Playwright (G16-11). If Dash refuses it, the fallback is: no restore on redraw, tabs still safe
  because they do not redraw; step 6 then states that in Notes and the PR body as a known gap.
- **C9 buttons.** A new `block_step_buttons(component, reasons)` in `da_lock_buttons.py`, used only on
  the right panel children (not the chat), when `open_questions > 0`. It matches by button label from
  one constant tuple `STEP_BUTTON_LABELS` in `da_disabled_reasons.py` (Confirm = `UNDERSTAND_PROCEED`,
  Build, Dispute, the "Send ... my senior" button, and the Accept test plan label, whose exact
  constant step 7 names in Notes), sets `disabled=True` and wraps with `off_hint(...,
  ANSWER_FIRST)`, `ANSWER_FIRST = "Answer the open questions first"`. It touches only those labels,
  so Show details, tabs, downloads and copy stay enabled (tested). `lock_buttons` (disable all) is
  not used.
- **Left as is (plan review FYI).** `QUESTIONS_OPEN` in `da_disabled_reasons.py` still says "answer
  them in the popup first"; C2 keeps all words, so it is not changed here. It goes in the PR body
  for Gian to rule on. Key handling (step 5) may need a small JS file under `assets/` if a Dash
  client-side callback cannot reach `keydown`; if so, the file is added to the step 5 touch list in
  Notes before the edit.

## Plan review (round 1 and 2)

Round 1: 2 Must fix, all fixed above. Round 2: 0 Must fix, APPROVED. Its Should fix items, applied:
- Step numbers in Decisions follow the table below: keyboard is step 6, draft callback step 7, the
  Accept test plan label constant is named in step 8 Notes, code review starts after step 10.
- Approach screen: `place_question_card` adds the reopen button and disables Send itself (with
  `off_line("Send", QUESTIONS_OPEN)`), reading the count from the card it is given, so
  `_approach_composer` and its three callers get no new argument.
- Step 4 does not add a second Reopen callback: it replaces the step 3 Reopen callback with one
  client-side callback for Answer later and Reopen (one writer per output, no duplicate-output error).
  Step 3 therefore keeps the old server Reopen output on the card's `style` only until step 4.
- The wrapper around the composer has id `da-composer-slot`; the card's `style` and the wrapper's
  `style` are the two outputs toggled together.
- Argument name `opened` of `question_modal` is kept (no rename, Z3); only its meaning is "shown".
- C8 fallback: if Dash refuses the one-callback draft, STOP and open `needs-gian` (the restore after
  a redraw is part of C8); do not ship the gap on my own.
- Key picks (step 6) are done in the draft callback's JS or by clicking the radio, never by a second
  callback that writes `QUESTION_OPTIONS_ID.value`.
- PR body notes for Gian: `QUESTIONS_OPEN` wording; on the Approach screen the step buttons are in
  the chat composer and stay usable after Answer later (C9 covers the right panel only).

## Z1 baseline (untouched branch, after the merge)

Counts are written by step 1 (5 batches of the builder rule). Red before any G16 code = stop, open
`needs-gian`.

| Batch | Command | Pass | Fail | Skip |
|---|---|---|---|---|
| 1 | `pytest tests/ops` | 687 | 0 | 0 |
| 2 | `pytest tests/test_da_a*.py` | 867 | 0 | 1 |
| 3 | `pytest tests/test_da_[b-f]*.py` | 1036 (+2 xpassed) | 0 | 0 |
| 4 | `pytest tests/test_da_[g-q]*.py` | 896 | 0 | 0 |
| 5 | `pytest tests/test_da_[r-z]*.py tests/test_db_tbl_*.py` (the builder rule's other patterns match no file and make pytest stop; these two cover every remaining file) | 1823 | 0 | 0 |
| R2 | `tests/test_da_g12_every_page_opens.py` (inside batch 4) | 8 | 0 | 0 |
| R3 | `tests/test_da_g12_click_paths_browser.py` (inside batch 4) | 3 | 0 | 0 |

Total 5309 passed, 2 xpassed, 1 skipped, 0 failed on the untouched branch (11 Dec 2026).

## Steps

| # | Step | Touch | Proof |
|---|---|---|---|
| 0 | **Current phase.** CLAUDE.md "Current phase" names Fix G16 (spec, plan, branch, PR into `auto/phases-7-10`), Upgrade I merged (PR #142); stays under 6,000 bytes | `CLAUDE.md` | size test |
| 1 | **Z1 green baseline.** Full pytest in the 5 batches plus R2 and R3 on the untouched branch; write the counts above. No code change | this plan | counts in plan |
| 2 | **Z2 characterisation + old-data rows.** Map G12 Q1 to Q4 and G13 Q1/Q2 (one question at a time, Recommended preselected, Back/Next/Finish, one "Your answers:" message, Send off with the hint, reopen button, "I need help" to the Inbox, G13-12 one Inbox item) and the G15 L4 redraw guard to existing tests; for each gap write a test that passes on the untouched code, in one new file. Old-data row in `tests/da_old_shapes.py`: a request with 3 open questions, question 2 answered, popup closed; checked by one new test | `tests/test_da_g16_pinned.py`, `tests/da_old_shapes.py`, `tests/test_da_g16_old_shapes.py`, this plan | green on untouched source |
| 3 | **C1, C2, C6, C7 the card, drawn in the chat slot (both composers).** `question_modal` (name kept) returns a `dmc.Paper` with border, a "Questions" label with the count, same ids and constant words, `style` display from `popup_open` (argument `opened` becomes `shown`); `place_question_card` puts it in the chat box over the last child, after the chat lock swap; `_with_popup` places it instead of appending a modal; `_approach_composer` gains the reopen button and the Send hint. The existing Reopen callback now outputs the two styles. Old tests change only where they read `opened`/`dmc.Modal` (spec lines C1, C7; each named in Notes) | `src/layouts/da_question_popup_layout.py`, `src/layouts/da_developer_assistant_page.py` (`place_question_card`, `_approach_composer`), `src/callbacks/screen_callbacks/da_developer_assistant_page_callbacks.py` (`_with_popup`, order in `_show_page`), `src/callbacks/screen_callbacks/da_question_popup_callbacks.py` (Reopen outputs), old tests that call `question_modal`/`_with_popup`: `tests/test_da_f1_decision_popup.py`, `tests/test_da_g13_package_popup_draw.py`, `tests/test_da_g13_popup_keys.py`, `tests/test_da_g13_popup_matrix.py`, `tests/test_da_g13_popup_shape.py`, `tests/test_da_question_popup.py`, `tests/test_da_question_popup_layout.py`, `tests/test_da_understand_answers.py` (only the lines that read Modal/opened or call `_with_popup([], ...)`), new `tests/test_da_g16_card.py` (card in chat slot, no Modal in the page, package screen card, locked chat keeps card) | G16-1 (unit part), G16-5 |
| 4 | **C3 Answer later, Reopen, Finish.** The Answer later button (left, subtle) next to Back and Next/Finish; one client-side callback toggles the card's and the composer's `style` for Answer later and Reopen (browser only, no save); Finish sends one "Your answers:" and the chat box returns | `src/layouts/da_question_popup_layout.py`, `src/callbacks/screen_callbacks/da_question_popup_callbacks.py`, `tests/test_da_g16_answer_later.py` (including Reopen then Next with no revision error) | G16-2, G16-3, G16-4, G16-1 (Playwright) |
| 5 | **C4 height, C6 look.** Card max height 50% of the chat panel with its own scroll and a sticky footer for the buttons; style constants in `da_styles` (theme colours only) | `src/layouts/da_question_popup_layout.py`, `src/styles/da_styles.py`, `tests/test_da_g16_card_browser.py` | G16-6 (Playwright, 1366 x 768, 4 and 9 options) |
| 6 | **C5 keyboard.** Keys 1 to 9 pick an option outside the text box; Enter in the text box does not send; Enter on Next/Finish presses it; focus on the first option on open and on Next/Back. Client-side callback on `QUESTION_KEY_ID`; an `assets/` JS file only if Dash cannot do it (added to this touch list in Notes first) | `src/callbacks/screen_callbacks/da_question_popup_callbacks.py` (clientside), `tests/test_da_g16_card_browser.py` | G16-7 |
| 7 | **C8 draft kept.** The single client-side draft callback of Decisions; tab switches, "Show details" and the PDF download leave the card as it was | `src/layouts/da_question_popup_layout.py`, `src/callbacks/screen_callbacks/da_question_popup_callbacks.py`, `tests/test_da_g16_card_browser.py` | G16-11 (Playwright) |
| 8 | **C9 blocked buttons with the reason.** `block_step_buttons` and `STEP_BUTTON_LABELS`/`ANSWER_FIRST` as in Decisions, called in `_show_page` on the right panel when `open_questions > 0`; Show details, tabs, download and copy stay on (tested) | `src/agents/da_disabled_reasons.py`, `src/layouts/da_lock_buttons.py`, `src/callbacks/screen_callbacks/da_developer_assistant_page_callbacks.py` (`_show_page`), `tests/test_da_g16_blocked_buttons.py`, `tests/test_da_g16_card_browser.py` | G16-12 |
| 9 | **Redraw guard and Inbox.** Playwright: card open, left alone 20 s, `show_page` once (G16-9); "I need help" plus a rule exception in one round gives one Inbox item (G16-8); AF-2 label scan and G15 L5 colour test green (G16-10) | `tests/test_da_g16_card_browser.py`, `tests/test_da_g16_inbox.py` | G16-8, G16-9, G16-10 |
| 10 | **Docs and screenshots.** Work test added to `docs/build-work-test.md`; screenshots at 1366 and 1920 px in `docs/`; smoke check line if the smoke check lists screens; `CLAUDE.md` current phase says "built, in code review" | `docs/build-work-test.md`, `docs/` images, `src/da_smoke_check.py` only if it lists screens (Notes), `CLAUDE.md` | smoke check output |

Code review starts after step 10 (max 3 rounds, results written below). Z5 question is added to
the reviewer prompt: "Does this change the behaviour of anything this spec does not name?"

## Open questions

None yet.

## Notes

Step 2 (11 Dec): Q1 to Q4 and G13 Q1/Q2, "I need help" to one Inbox item (G13-12) and the
"Your answers:" message are already pinned by `test_da_question_popup*.py`, `test_da_g13_popup_*.py`,
`test_da_g13_help.py`, `test_da_f1_decision_popup.py`; the G15 L4 redraw guard by
`test_da_g15_redraw_browser.py`. Gaps filled in `tests/test_da_g16_pinned.py` (Send off with the
placeholder hint and the U1 tooltip, the popup drawn hidden at question 2 when `popup_open` is false,
three answers give one "Your answers:" message) and `tests/test_da_g16_old_shapes.py` (the closed-popup
row: reopen button reads "(3)", question 2 kept). New helper
`three_questions_popup_closed_request` in `tests/da_old_shapes.py` (not in the pack, whose size is
pinned). All 4 new tests pass on untouched source; ruff clean. Step 3 must change
`test_da_g16_pinned.py::test_the_popup_is_drawn_open_or_closed_from_popup_open` (reads Modal `title`)
under spec lines C1 and C7.

Step 3 (11 Dec): `question_modal` returns a `dmc.Paper` (id `da-question-modal`, `style` display from
`opened`, which means "shown"). New in the layout file: `COMPOSER_SLOT_ID`, `HIDDEN`. In the page
file: `chat_box_of`, `place_question_card(page, card, open_questions)` (the count is a third argument
because the card holds no count; the plan said "read from the card"), `_card_slot`, `_find_id`,
`_waiting_box`. `replace_composer` now swaps only the slot's content when a card is present and clears
the slot's `display: none` so card and waiting line both show. `_with_popup` places the card, and
falls back to appending it for a page with no chat box (the old tests call it with `[]`). The Reopen
callback outputs the card and slot styles. Old tests edited (spec lines C1, C7, they read Modal
`opened`/`title`): `test_da_f1_decision_popup.py` (2), `test_da_question_popup.py` (1),
`test_da_question_popup_layout.py` (1), `test_da_understand_answers.py` (1), `test_da_g16_pinned.py`
(1). New `tests/test_da_g16_card.py` (3 tests: card in chat box and no Modal, package screen card with
reopen and Send off, locked chat keeps the card). Other listed old tests needed no edit. Full run:
batch 1 687, batch 2 867 (1 skip), batch 3 1036 (2 xpassed), batch 4 903 (includes R2 8 and R3 3 and
the G13 popup Playwright tests), batch 5 1823; 0 failed. ruff clean.

Step 4 (11 Dec): Answer later button (`QUESTION_LATER_ID`, `ANSWER_LATER_LABEL`) on the left of the
button row, Back/Next in a group on the right. The step 3 server Reopen callback is replaced by one
client-side callback (`FLIP_BODY`) for Answer later and Reopen: browser only, no save. Test
`tests/test_da_g16_answer_later.py` (3 tests, the Playwright one is G16-3: Answer later, Reopen, Finish,
no "changed elsewhere"; ran, not skipped). Z4 for this step: batch 4 in full (906 passed, includes R2
and R3) plus the other files that import the changed popup code (168 passed); batches 1, 2, 3 and 5
do not touch the popup and are run in full once more before code review. G16-2 and G16-4 are pinned
already by the G13 popup tests and `test_da_g16_pinned.py`; G16-1's Playwright part comes with step 5.

Step 5 (11 Dec): style constants `QUESTION_CARD` (maxHeight 50%, overflowY auto), `QUESTION_CARD_HIDDEN`,
`QUESTION_WRAP` (`display: contents`, so the 50% is of the chat box), `QUESTION_FOOTER` (sticky button
row) in `da_styles.py`; the card's shown style is now `QUESTION_CARD`, not `{}` (the client-side flip
writes the same JSON), so five old assertions that read `style == {}` now read `"display" not in
style` (spec C4/C7). New `tests/test_da_g16_card_browser.py`: G16-1 (no modal, message box and Send
hidden, card visible) and G16-6 (card at most half the chat box, 9 options scroll inside, Back/Next
inside the chat box), at 1366 x 768, both ran and passed.
**WAITING #143:** measured at 1366 x 768 the chat box is 538 px, so 50% is 269 px, while 4 options plus
the reason box need 399 px; C4 and G16-6 cannot both hold, and the page is already 43 px taller than
768 before G16 (chat bottom at 791). Recommendation: card max height 75%. The "4 options fit" assertion
is left out until Gian answers. Z4: batch 4 in full (908 passed, includes R2 and R3) and the 109
popup/page/label-scan tests in other batches.

Step 5 rework (11 Dec, **#143 answered by Gian: option A plus the page height fix**, SO-4 style): C4 is
now 75% of the chat box (`QUESTION_CARD` maxHeight 75%, 403 px at 1366 x 768). Test
`test_g16_6_the_card_stays_within_75_percent_and_scrolls_inside_itself`: 4 options with the reason box
fit with no inner scroll (assertion back on), 9 options scroll inside the card, Back and Next stay
inside the chat box. Page height: `PAGE` padding "20px 28px" to "8px 28px 4px" (shared by the other
pages' shells, only a smaller gap), the request page header `mt`/`mb` from "sm" to 4; the chat bottom
went from 791 to 763 px. Spacing only: no content, words, colours, ids or callbacks changed. New test
`test_g16_6_the_chat_bottom_is_within_768_px_at_1366_x_768`. Z4: all `tests/test_da_g[1-9]*.py`
(477 passed, includes R2, R3, the AF-2/G15 label scans, G15 L4 redraw guard and G15 colours).
Before/after screenshots at 1366 and 1920 come with step 10 (the "before" from the step 4 commit).

Step 6 (11 Dec): C5 keys. `KEYS_BODY` (in `da_question_popup_callbacks.py`) is a keydown listener (keys
1 to 9 click that radio when the focus is not in a text box or textarea) plus a focus move to the
checked option whenever a different question is drawn. It runs inside `ENTER_TO_SEND_JS` (page
callbacks file, one added line), because a second callback writing `KEYS_ID` was refused by Dash in the
browser ("Duplicate callback outputs"). Enter in the reason box adds a line (its id is not the chat
box) and Enter on Next/Finish is the browser's button press, so no code for those. Tests G16-7 in
`test_da_g16_card_browser.py` (2: keys 2 and 1 pick options with focus on a radio; keys and Enter in the
reason box change nothing). Z3 reason for the extra file `da_developer_assistant_page_callbacks.py`:
the only place that can run the script without a duplicate output. Z4: all `tests/test_da_g[1-9]*.py`
(479 passed); batches 1, 2, 3 and 5 run in full before code review.

Step 7 (11 Dec): C8 draft. New store `da-question-draft` (`QUESTION_DRAFT_ID`, in the layout, memory)
and one client-side callback `DRAFT_BODY` in `da_question_popup_callbacks.py`: Inputs options, text and
key, State draft, Outputs options value, text value and the draft: one callback, so Dash accepted the
ids as Input and Output together (the Decisions fallback was not needed). A real edit (an `input`
event inside the card) is only timed; a card drawn (the key input fired) with the same key gets the
draft written back, and for 1.5 s after that the draft is written back again if the server's empty box
lands later, unless the user typed since; every other call saves the draft. Earlier tries failed
because a blur `change` passed for an edit and because fast typing merged calls (a test caught
that: typed text was cut to "1 a"); found with a console print, since removed. New test G16-11 (type, click Summary, redraw by
`set_props('da-refresh')`, option and text are back); the Approach tab is still locked at that point of
the flow, so the test uses Summary only. Z3: `da_developer_assistant_page.py` (one `dcc.Store` line and
the id import). Z4: the G16 browser files, G13 popup browser tests, G15 redraw guard, R2 and R3: 24
passed, then the step 6 and 7 browser tests again after the ruff fix.

Step 8 (11 Dec): C9. `ANSWER_FIRST`, `STEP_BUTTON_LABELS` (Confirm = "Proceed with this
understanding", Build, Dispute, "Accept test plan" = `approach_flow.ACCEPT_PLAN_OPTION`) and the
"Send ... my senior" pattern in `da_disabled_reasons.py`; `is_step_button` and `block_step_buttons` in
`da_lock_buttons.py`; `_with_popup` calls it on the right panel (grid child 2) when questions are open.
A test pins the labels to the flow constants. Reading, copying and tabs are not touched (tested).
**WAITING #144:** C9 says "in the right panel", but today every step button (Confirm, Build, Dispute,
Send to my senior, Accept test plan) is in the chat composer, so the right panel holds none and the
rule is only a guard there. After Answer later the composer shows again with those buttons on. Option A
(built, as the spec says) or B (also switch off the composer's choice buttons, one more step). The drawn
page test therefore checks that the right panel's other buttons stay on, not that a step button exists.
Z4: all `tests/test_da_g[1-9]*.py`: 483 passed (includes R2, R3, label scans and G15 guards).

Step 9 (11 Dec): G16-9 added to `test_da_g16_card_browser.py` (card open with a typed draft, 20 s
alone, `SHOW_PAGE_CALLS` unchanged, no "Opening...", draft still there). G16-8 in new
`tests/test_da_g16_inbox.py` (help plus exception in one round, one Inbox row with one exception ask;
same flow as G13-12, now named for G16). G16-10: the G15 label scan and colour tests ran green with the
card in the tree. Run: those files plus the G15 redraw guard, 12 passed; ruff clean. No source change.

Step 10 (11 Dec): `docs/build-work-test.md` section "After the Fix G16 merge"; screenshots
`docs/g16-card-1366.png` and `docs/g16-card-1920.png` made by `test_g16_screenshots_for_the_docs`
(runs only when `logs/da_shots.flag` exists; the flag was left in `logs/`, so those two files are
rewritten on each local run: the flag may be deleted). `CLAUDE.md` says "built, in code review". The
smoke check lists no screens, so it is unchanged. The "before" screenshot was not taken (the step 4
commit has no tool to redraw it): only "after" images exist.

Fix commit 1ea3527 (Z3 reason): step 8's `_with_popup` read `page[-1]` and failed on the empty page
that 3 old tests in `tests/test_da_f1_decision_popup.py` pass in; the guard `if page else None` is the
whole change, and those tests are unedited. Commit 47427c6: `tests/test_da_workspace_screen.py`
counts the callbacks of the page file; the draft callback (spec C8) is one more, so the expected
number gets `+ 1` (spec line C8; the Reopen callback was replaced, not added).

## #144 answered: option B (11 Dec)

Gian chose B: while questions are open the chat composer's step buttons are off too, also after
Answer later, with the ANSWER_FIRST tooltip; they come back when Finish sends the answers. Change:
`is_step_button` (`da_lock_buttons.py`) is also true for every `da-choice` button except "I need help
deciding"; `_with_popup` calls `block_step_buttons` on the chat composer before the card is placed.
Right panel blocking from step 8 stays. Tests: two Playwright tests in `test_da_g16_answer_later.py`
(Understand: the Confirm bar is not drawn at all while questions are open, so there the browser test
shows no usable step button and no state change, and the unit test in `test_da_g16_blocked_buttons.py`
pins that a drawn Confirm bar is off with the tooltip and help stays on; Approach: design buttons off
with the tooltip on keyboard focus, a forced click changes no revision, after Finish they are on). The
package question has no preselected answer, so the test picks one and types a reason. Run: all
`tests/test_da_g[1-9]*.py` 492 passed (R2, R3, AF-2 and G15 label scans, G15 L4 redraw guard
included), batch 3 1036 passed + 2 xpassed, popup/answers/workspace files 52 passed, ruff clean.
Z3 reason: none beyond the touch list above. "Fix it" is still not on the step list (left as before).

Code review of this change (round 3, 11 Dec): 0 Must fix, 2 Should fix. Done (SO-4): "Cancel build"
and "Cancel test" stay on even as `da-choice` buttons (the file's own rule: a person must always be
able to cancel; test extended). "Get help" (escalate to a senior) is switched off like any other
choice that changes the request status, as the instruction says; Gian may rule otherwise (PR body).
FYI left: the Understand browser line `confirm.count() == 0 or ...` is always true (the unit test is
the proof there); two tooltips may stack on an Approach button that has a G7 hint; Refine and Handoff
buttons are not blocked; the block is browser-side only (no server refusal of a stale click).

## Code review log

Round 1 (11 Dec): 3 Must fix, 4 Should fix, 4 FYI. Done:
- Must 1 (draft carried across requests): the draft now stores `window.location.search` and is
  restored only when it matches; new test `test_g16_11_a_draft_is_not_carried_into_another_request`
  (checked: fails without the fix).
- Must 2 (G16-12 proof): `test_g16_12_tabs_and_the_right_panel_stay_usable_with_the_card_open`
  (right panel scrolls, every enabled tab opens, the card stays). At the Understand checkpoint only
  Summary is enabled, and the Tests tab PDF button needs a finished build, so the report download is
  not tried with an open question in a browser (known gap; the download callback does not read the
  open question count).
- Must 3: Notes above for step 10, 1ea3527 and 47427c6.
- Should: docs button label fixed to "Answer the open questions (n)". #144 facts corrected here: the
  Tests tab holds Dispute and "Send ... to my senior" (right panel, blocked while questions are open);
  Proceed, Build and Accept test plan are in the chat composer. "Fix it" starts a fix build and is not
  on `STEP_BUTTON_LABELS`: a question for Gian with #144. C6 "Questions" label: the title "Question
  N of M" is the label with the count (C2 keeps all words; an extra line would also push 4 options
  past the 75% height, 399 of 403 px); said in the PR body. Wider G16-3/G16-11 browser cases left as
  known gaps, named in the PR body.
Round 2 (11 Dec): 0 Must fix, PASS. Two Should fix done (SO-4): new test
`test_a_finished_build_with_an_open_question_blocks_dispute_and_keeps_the_report_on` draws a finished
build with a Must fix and an open package question: Dispute is off with the ANSWER_FIRST tooltip and
"Download report (PDF)" stays on (so the download gap above is closed at page level); the comment in
the older test corrected. FYI added: the draft is keyed by `location.search`, so if CodeVision at
work carries the request id in the path, re-check at the work test.
- FYI left (round 1): focus on reopen, number keys inside non-text inputs, the 1.5 s restore window, reopen
  button above the composer.
