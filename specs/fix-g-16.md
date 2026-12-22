# Fix G16: the question card takes the place of the chat box

Version 1.1 APPROVED, 8 Dec 2026 21:08 SGT (Gian: "Yes go ahead"); 21:11 adds C8/C9 (the right
panel stays usable while questions are open). From the project chat on 8 Dec:
the question popup opens as a centred window on top of the page; Gian wants it to replace the chat
box at the bottom of the chat, the way Claude turns its chat box into a questionnaire. **Queued after
Upgrade I is merged** (order: G13 building, then G14, G15, Upgrade I, G16). Branch `phase-g-fix-16`,
cut from the newest `origin/auto/phases-7-10` after Upgrade I. Builder: commit this spec as
`specs/fix-g-16.md` first. Normal build: plan with `## Steps`, plan review, small steps with tests,
code review (max 3 rounds, results in the plan), full pytest, ruff, smoke check, screenshots at 1366
and 1920 px. Commit subjects "G16 step N". PR into `auto/phases-7-10`; the chief merges. **G13 Part 0
(Z1 to Z5) applies word for word**, with characterisation tests for the question popup as G12 Q1 to
Q4 and G13 Q1/Q2 left it (one question at a time, Recommended preselected, Back/Next/Finish, one
"Your answers:" message, Send disabled with the hint while questions are open, the reopen button,
"I need help" answers to the Inbox) and for the G15 redraw guard (L4).

## Screens and flows this touches

Developer Assistant request page: the chat area at every step that can ask questions (Understand,
the rule check, design advice, Refine). The right panel tabs (C8, C9) stay usable while the card is open. Nothing else. No change to saved data or to how answers are
stored and sent.

## Saved data from older versions: what still reads it

Open questions saved before G16 (G12/G13 popup state: questions, index, answers, popup open or
closed) open in the new card exactly where they were. Old-data pack row: a request with 3 open
questions, question 2 answered, popup closed.

## Part 1. The card

| # | Piece |
|---|---|
| C1 | **Same place as the chat box.** While questions are open and the card is shown, the chat input area (message box `da-message` and Send `da-send`) is replaced by the question card, same width, at the bottom of the chat panel. The chat history above stays visible and scrollable. No `dmc.Modal`, no overlay |
| C2 | **Same content as today.** Header "Question N of M", the question text, "Suggested wording" when there is one, the options as a radio list with Recommended first and preselected, "My own answer" last, the reason / own answer / help box when the option needs it, the error line, then the buttons. All words stay the constants in `da_question_popup_layout.py` (AF-2 label scan) |
| C3 | **Buttons:** **Answer later** (left, subtle), **Back**, **Next** / **Finish** (right). Answer later folds the card back into the normal chat box, with Send disabled and its hint, and the existing reopen button "Answer the open questions (N)" under it. Reopen brings the card back at the same question with the answers kept. Finish sends one "Your answers:" message as today and the chat box comes back |
| C4 | **Keeps its height sensible.** The card grows with its content up to 50% of the chat panel height, then scrolls inside itself; Back/Next stay visible (sticky footer). At 1366 x 768 a question with 4 options and the reason box fits without scrolling the page |
| C5 | **Keyboard.** Number keys 1 to 9 pick that option when the focus is not in the text box; Enter in the text box does not send (Shift+Enter is not needed); Enter on Next/Finish presses it. Focus moves to the first option when the card opens and when Next/Back changes the question |
| C6 | **Looks like part of the chat.** Light border, the same rounded corners and padding as the chat box, a small "Questions" label with the count; the Recommended option shows the existing tag. No new colours (use theme colours only; G15 L5 colour test must pass) |
| C8 | **The right panel stays fully usable while questions are open (Gian, 8 Dec 21:11).** So the developer can read the Summary, Discovery, Approach or Tests tab before answering: no overlay or dimming on the right panel; it scrolls; every tab that is enabled at this step can be clicked; links, "Show details" toggles and downloads (test report PDF) work. Switching tabs does **not** close the card, change the question, or lose anything typed or picked on the current question (the current choice and text are kept in a browser-side store until Next/Back/Finish, and the card is drawn from it after any redraw) |
| C9 | **Actions that would move the request on stay blocked, with the reason.** Buttons in the right panel that change the request's step (Confirm, Build, Accept test plan and similar) stay disabled while questions are open, with the G13 disabled-button tooltip "Answer the open questions first". Read-only actions (tabs, scroll, toggles, downloads, copy) are never blocked by open questions |
| C7 | **Same callbacks and IDs.** Keep `QUESTION_OPTIONS_ID`, `QUESTION_TEXT_ID`, `QUESTION_ERROR_ID`, `QUESTION_BACK_ID`, `QUESTION_NEXT_ID`, `QUESTION_REOPEN_ID`, `QUESTION_KEY_ID`. `QUESTION_MODAL_ID` becomes the card container's id (its `opened` output becomes a `style`/`display` output, or a new boolean store; pick the smaller change and say which in the plan). `show_page` draws the card in the chat input slot instead of appending a modal to the page. One redraw per Next/Back at most; no redraw loop (G15 L4 guard) |

## Acceptance

| ID | Given / When / Then |
|---|---|
| G16-1 | Given 3 open questions, when the request page opens, then the card is in the chat input slot, the message box and Send are not shown, there is no modal or overlay, and the chat history scrolls (Playwright) |
| G16-2 | Given the card, when Next is pressed twice and Finish once without other clicks, then the Recommended answers are sent as one "Your answers:" message and the chat box is back with Send enabled |
| G16-3 | Given the card at question 2, when Answer later is pressed, then the chat box shows with Send disabled and the hint, the reopen button reads "Answer the open questions (3)", and Reopen shows question 2 with answer 1 kept |
| G16-4 | Given "My own answer" chosen, then the own answer box shows; Finish with fewer than the required characters shows the error line and sends nothing |
| G16-5 | Given an old request saved with the popup closed at question 2, then it opens with the reopen button and Reopen shows question 2 |
| G16-6 | Given a question with 4 options and the reason box at 1366 x 768, then Back/Next are visible without scrolling the page; with 9 options the card scrolls inside itself and Back/Next stay visible |
| G16-7 | Given the card open, when key 2 is pressed outside the text box, then option 2 is chosen; Enter in the text box does not send |
| G16-8 | Given an "I need help" answer and a rule exception in one round, then one Inbox item holds both as today (G13-12) |
| G16-9 | Given the page left alone 20 s with the card open, then `show_page` ran once (G15 L4 guard) |
| G16-11 | Given the card open at question 2 with "My own answer" picked and text typed, when the developer clicks Summary, scrolls it, clicks Approach, opens a "Show details" toggle and comes back, then the card is still at question 2 with the same choice and text, and nothing was sent (Playwright) |
| G16-12 | Given the card open, then every tab enabled at that step is clickable and the right panel scrolls; Confirm/Build-type buttons are disabled with "Answer the open questions first" on hover; the test report download works |
| G16-10 | G12 Q1 to Q4 and G13 Q1/Q2 characterisation tests pass; AF-2 label scan passes |

## Work test (for `docs/build-work-test.md`)

1. Start a request whose summary leaves 2 or 3 gaps. The questions appear in place of the chat box;
   scroll the chat while answering.
2. With the card open, pick an answer, then open the Summary and Approach tabs on the right and
   scroll them. Come back: the card and your answer are unchanged.
3. Press Answer later, then reopen with the button: same question, earlier answers kept.
4. Finish: one "Your answers:" message, the chat box is back.

## Out of scope

- Changing which questions are asked, their wording or how answers are stored.
- Asking several questions on one screen.
