# Fix G17: AI questions in the card, folder buttons, and one clear path to Handoff

Version 1.2 APPROVED, 13 Dec 2026 18:37 SGT: adds C-S1b (answer to #148, Gian: "go ahead with
your recommendations") and the #147 known red. Version 1.1 APPROVED 15:32 (Gian: "go ahead
proceed. i give you full authority").
Version 1.0 written 15:20 after Gian: "Go ahead and write the specs so that we can start the build."
D1 and D2 are decided on their defaults (see the end); D2 is written into C5. Source: home test
13 Dec (`claude/home-test-2026-12-13-findings.md`, H13-1 to H13-4; H13-3 is replaced by H13-4).

Branch `phase-g-fix-17`, cut from the newest `origin/auto/phases-7-10` (G16 is merged there, PR
#146). Builder: commit this spec as `specs/fix-g-17.md` first. First plan step also corrects
"Current phase" in `CLAUDE.md` (it still says G16 is in code review). Normal build: plan with
`## Steps`, plan review, small steps with tests, code review (max 3 rounds, results in the plan),
full pytest, ruff, smoke check, screenshots at 1366 and 1920 px. Commit subjects "G17 step N". PR
into `auto/phases-7-10`; the chief merges. **G13 Part 0 (Z1 to Z5) applies word for word.** Write
characterisation tests first for: the Approach `choices` step as it is today; the Refine box
(`make_refine_box`, 8-1/8-2/8-12); the Handoff box (`make_handoff_box`, 10-1 to 10-10); the G16
card (G16-1 to G16-12). Tests that this spec changes on purpose are rewritten in the step that
changes them, each named in the plan with the reason.

**Known baseline red (#147, Gian 13 Dec 18:37: option A).** `tests/test_da_admin_screens_browser.py::
test_g1_8_capability_map_pictures` is red on the untouched branch. G17 does not touch the
capability map. List it as red before and after in the plan and in the PR body, and carry on. It is
fixed separately as **Fix G18** (queued after G17). Any other red test still stops the build (Z1).

Three parts, built in this order: A (small), B (small), C (largest).

## Screens and flows this touches

Developer Assistant request page only: Approach `choices` step (part A); Workspace `start` step
(part B); Build and Test after the code is written (`b_written`) and Handoff (part C). No change to
Understand, Discover, the Tester, the Inbox or Admin.

## Saved data from older versions: what still reads it

| Saved before G17 | Opens as |
|---|---|
| Approach at `choices` with pending choices | The card at question 1, no answers picked |
| Handoff step `h_start` or `h_blocked_findings` | The Part C table, from the findings as they are now |
| Handoff step `h_checking` (waiting for Check my folder) | Case 2 with Ready for handoff (the folder is read again on that click) |
| Handoff step `h_blocked_folder` | "Your edits found" (C-S3) when scanned edits wait, else Case 2 |
| Re-scanned edits not yet checked | "Your edits found" (C-S3) |

Old-data pack rows: one per line of this table.

---

## Part A. Real AI questions use the question card (H13-1)

**Rule (Gian, 13 Dec):** a real question from the AI is a question card. An action (Search,
Confirm, Accept, Build, Use folder, Re-scan, Ready for handoff...) stays a button.

| # | Piece |
|---|---|
| A1 | **Approach design choices use the G16 card.** At step `choices`, the card replaces the chat box exactly as G16 C1 to C9 (same place, same keyboard, Answer later, reopen button, right panel usable, step-changing buttons blocked). Same layout file, same IDs; a `kind` of `understand` or `approach` tells the callbacks which flow the answers go to |
| A2 | **Card content for a design choice.** Header "Question N of M" (M = pending choices). The question, then the impact line under it (today "Decides whether..."). Options = the short labels (`button_labels()`), each with its full text (`full_text`/option) shown under the label in small text, which replaces the W21-25 tooltip. Then "I need help deciding", then "My own answer" (the existing custom answer rules, `custom_answer_problem`, up to 300 characters) |
| A3 | **No option is preselected.** Design choices have no Recommended option on purpose (`DesignChoice` comment, rule R3). Next/Finish stay disabled until something is picked; the hint says "Pick an answer". Nothing else of the G16 card changes |
| A4 | **One AI call, after the last answer (Phase 4 rule kept).** Answers are kept as drafts until Finish: a new optional field on the Approach state (default empty, so old data reads fine) holds them, so Answer later, tab switches, redraws and a page reload keep them. **No AI call on Next or Back.** Finish applies the answers in order through the existing functions (`choose` / `submit_text`), so the existing single settling Generator call runs once, after the last one |
| A5 | **"I need help deciding" in the card** keeps today's meaning (the request waits with an open item, rule G5). On Finish, answers before it are applied; processing stops at the first help answer; the answers after it stay as drafts and the card reopens there once the help is resolved |
| A6 | **Chat record.** Finish posts one "Your answers:" message listing each question and the full text of the chosen option (or the own answer, marked as such), as Understand does. The Approach tab "Design decisions" list is unchanged |
| A7 | **Not changed (actions or routing, not questions; D1):** Refine lane choice, Explain simply / Help me decide, Enhance switch offer, Accept approach, Change something, Accept test plan |

## Part B. Workspace folder buttons (H13-2)

| # | Piece |
|---|---|
| B1 | **Label with a slash.** The remembered-folder button reads "Use /<name>", for example "Use /practice". Change is in the client-side `USE_BODY` in `da_workspace_callbacks.py` (`'Use /' + chip.name`) |
| B2 | **Colours swap when a remembered folder exists.** "Use /<name>" is the filled (primary) button and "Choose workspace folder" the light (normal) one. The same client-side callback that shows the Use button sets both buttons' style; the server draws "Choose workspace folder" filled as today, so with no remembered folder nothing changes |
| B3 | **No hover tooltip** (dropped by Gian). The browser never gives web pages a folder's full path anyway |
| B4 | Download mode and every other workspace step: unchanged |

## Part C. After the code is written: one clear path, Ready for handoff last (H13-4)

Applies at Build step `b_written` with status READY_FOR_REVIEW or NOT_PASSING, and to Handoff.
**Get help** stays on every state, as today. The Refine text box ("Tell me what to change or fix")
stays as today on every state (cap rules unchanged).

### Words

| Word | Meaning |
|---|---|
| Open fixes | `findings_check` returns any blocker: a Must fix open, a Should fix neither fixed nor accepted, label Not passing or Unable to assess, or the last tested run not finished |
| Your edits | The planned files in the folder differ from the last tested version (found by Re-scan or by Ready for handoff) and are not tested yet |
| Clean | Tests pass **and** no open fixes (C9) |

### The states

| State | When | Buttons (left to right) | Line above / under the buttons |
|---|---|---|---|
| **C-S1 Case 1** | Open fixes, no edits waiting | **Re-scan** (filled), Restore an earlier version (only per C5), Get help | Under: "Handoff unlocks when F-1 and F-2 are fixed or accepted." (the open items by ID; for a label blocker its existing text). Hint for Re-scan stays: "Reads your own edits so the Tester checks them." |
| **C-S1b Case 1 after the developer's own edits failed** (a C2 run ended NOT_PASSING; today's `_edit_buttons`) | Open fixes, the newest run is a check run of his edits that did not pass | **Re-scan** (filled), **Fix my edit**, **My edit is right, the requirement was wrong**, Restore an earlier version (per C5), Get help. **"I'll fix it myself" is removed** (it only said "Edit the file, then press Re-scan", which Re-scan already is). At most 5 buttons | **One line only** under the buttons: the G15 P2 Must fix note and the handoff line are merged, e.g. "Your edits pass all tests. Handoff unlocks when F-1 (Must fix) is fixed: see the Tests tab." The G15 P1 confirm ("Build N did not pass... Restore anyway?") is kept as it is |
| **C-S2 Case 2** | No open fixes, no edits waiting | **Ready for handoff** (filled), Restore an earlier version (only per C5), Get help | Hint: "Last step: checks your folder still matches the tested version, then hands off." |
| **C-S3 Your edits found** | Edits waiting (after Re-scan, or after Ready for handoff found a difference) | **Run tests on my changes** (filled), **Discard my changes**, Get help | Above: "I found your edits in a.py, b.py. They are not tested yet." No Re-scan, no Restore, no Ready for handoff |

Ready for handoff is **hidden** (not disabled) in C-S1 and C-S3. Re-scan is **hidden** in C-S2 and
C-S3. "Check my folder" and "Check my edits" are gone (C6, C2).

### Pieces

| # | Piece |
|---|---|
| C1 | **Re-scan (C-S1 only).** Reads the planned files as today. Changes found: go to C-S3. No changes: chat line "No changes made. I only read the planned files." and stay in C-S1 |
| C2 | **Run tests on my changes** is the new label of "Check my edits" (`CHECK_LABEL`); same function (Layers A, B, C on his text). Also the chat line `NOT_TESTED_LINE` and any other text naming "Check my edits" or "Check my folder" use the new words. Result clean (C9): go to C-S2. **No automatic handoff** (Gian picked option A: he reads the new result first). Not clean: go to C-S1; Restore is shown (C5) |
| C3 | **Discard my changes** is the existing "Undo my edits (back to build N)" (`undo_label`), moved out of the restore picker to its own button. It opens the existing restore preview first as a confirm: names each file it replaces and says the edits stay saved on the server (existing `restore_preview` warning). Confirm: back to the state before the edits (C-S1 or C-S2, from the findings). Cancel: nothing changes |
| C4 | **Restore an earlier version** keeps its picker of tested builds and its preview. The "Undo my edits" entry leaves the picker (it is C3 now) |
| C5 | **When Restore an earlier version shows.** Only when more than one tested version exists **and** the newest tested version came from the developer's own edits (a C2 run) **or from an AI rebuild** (Fix it, a lane, a typed change; D2). So: hidden after the first build (C-S1 and C-S2); shown after a C2 run (failed: C-S1; clean: C-S2) and after an AI rebuild; hidden after Discard of first-time edits; never shown in C-S3. Restoring a set re-runs nothing: the request lands in C-S1 or C-S2 from that set's findings |
| C6 | **Ready for handoff reads the folder itself (one click).** It becomes a browser button like Re-scan: one click reads the planned files, then the server runs, in one step, (1) `findings_check` as a guard (open fixes: refused, same message as today, audit `handoff_blocked`) and (2) the compare with the last tested version. **Equal:** hand off as today (`_hand_off`: PR summary, status HANDED_OFF, audit, chat). **Different:** the differing text is saved as scanned edits exactly as a Re-scan would, the chat says "Your folder differs from the last test: a.py. Run tests on your changes or discard them.", and the screen goes to C-S3. The `h_checking` step and the "Check my folder" button are removed; `ready_for_handoff` and `final_check` become one server function |
| C7 | **Clearing fixes on the Tests tab.** **Accept, with reason** on the last open finding moves the screen to C-S2 straight away (no Re-scan, no reload). **Fix it** and the Refine text box start an AI rebuild as today; when it finishes the screen is drawn from the new findings (C-S1 or C-S2) |
| C8 | **Folder permission.** When the browser needs the developer's OK to read the folder, the Ready for handoff click asks for it first (existing Reconnect path), then carries on. Download mode: Re-scan stays "Upload folder to re-scan"; Ready for handoff opens the folder upload (as "Upload folder to check in" did) and its hint says "Asks you to upload your folder" |
| C9 | **"Clean" is tests pass AND no open fixes.** A C2 run whose tests pass but whose Tester review adds a Must or Should fix goes to C-S1, not C-S2 |
| C10 | **Unchanged guards.** NOT_PASSING is C-S1 (with today's `NOT_PASSING_LINE`). An open escalation locks every button but Get help, as today; a direct server call to hand off is still refused ("A senior is looking at this request."). The Refine cap closes the text box only. The server-side findings guard stays even though the button is hidden |
| C11 | **Words are constants** in the agents files (R12 rule; AF-2 label scan): `READY_LABEL`, the new `RUN_TESTS_LABEL`, `DISCARD_LABEL`, `HANDOFF_LOCKED_LINE`, `NO_CHANGES_MADE_LINE`, `FOLDER_DIFFERS_LINE`, `HANDOFF_HINT` |

---

## Acceptance

| ID | Given / When / Then |
|---|---|
| G17-1 | Given an approach with 2 design choices, when the step opens, then the card is in the chat input slot with "Question 1 of 2", the impact line, each option's label and full text, "I need help deciding" and "My own answer"; no option is preselected and Next is disabled (Playwright) |
| G17-2 | Given the card, when option 1 then option 2 are picked with Next and Finish, then the fake Generator is called exactly once, after Finish; one "Your answers:" message is posted; the plan is settled as today |
| G17-3 | Given answer 1 picked, when Answer later, a tab switch and a page reload happen, then Reopen shows question 1 with the answer kept, and no AI call was made |
| G17-4 | Given "I need help deciding" on question 1 of 2, when Finish, then the request waits with an open item as today and no settle call is made |
| G17-5 | Given "My own answer" shorter than allowed, when Finish, then the error line shows and nothing is sent |
| G17-6 | Given a browser that remembers folder "practice", then the start step shows "Use /practice" filled and "Choose workspace folder" light; with nothing remembered, only "Choose workspace folder", filled |
| G17-7 | Given the first build with F-1 and F-2 Should fix open, then C-S1: Re-scan and Get help only; Ready for handoff and Restore are not in the page; the line names F-1 and F-2 |
| G17-8 | Given C-S1 and no edits, when Re-scan, then "No changes made. I only read the planned files." and C-S1 again |
| G17-9 | Given C-S1 and an edited planned file, when Re-scan, then C-S3: Run tests on my changes, Discard my changes, Get help only |
| G17-10 | Given C-S3, when Run tests on my changes and the run is clean, then C-S2 with Ready for handoff; the request is NOT handed off; Restore is shown |
| G17-11 | Given C-S3, when the run's tests pass but the Tester adds a Should fix, then C-S1 with Restore shown |
| G17-12 | Given C-S3 after first-time edits, when Discard my changes and confirm, then the files are back to the last tested text, the preview named each file, and the screen is C-S1 with Restore hidden; Cancel changes nothing |
| G17-13 | Given C-S1 with F-1 and F-2 open, when both are accepted with a reason on the Tests tab, then C-S2 shows without a reload |
| G17-14 | Given C-S2 and an unchanged folder, when Ready for handoff (one click), then HANDED_OFF with the PR summary; no "Check my folder" step was shown |
| G17-15 | Given C-S2 and an edited planned file, when Ready for handoff, then C-S3 with the chat line naming the file; then Run tests (clean) gives C-S2, and a second Ready for handoff hands off |
| G17-16 | Given C-S2 and the folder needing permission again, when Ready for handoff, then the browser asks first, then the check runs |
| G17-17 | Given an open escalation, then only Get help works; a direct call to hand off is refused as today (10-45) |
| G17-18 | Given NOT_PASSING, then C-S1 with `NOT_PASSING_LINE`; Ready for handoff is not in the page |
| G17-19 | Old-data pack: every row of the old-data table opens as written |
| G17-20 | Download mode: Re-scan reads "Upload folder to re-scan"; Ready for handoff opens the upload; an equal upload hands off; a different upload gives C-S3 |
| G17-21 | No text on the page says "Check my edits", "Check my folder" or "Undo my edits"; AF-2 label scan and the G15 L5 colour test pass |
| G17-22 | The characterisation tests listed at the top still pass, except the ones the plan names as changed on purpose |
| G17-23 | Given an AI rebuild (Fix it) after the first build, then Restore an earlier version is shown (D2) |
| G17-24 | Given a C2 run of the developer's edits ended NOT_PASSING, then C-S1b: Re-scan, Fix my edit, My edit is right, Restore, Get help; "I'll fix it myself" is not in the page; exactly one line under the buttons names what is left. Fix my edit and My edit is right behave as today (8-6, 8-8) |

## Smoke check

Update the Handoff path in `src/da_smoke_check.py`: Ready for handoff (one click, folder equal) ->
HANDED_OFF. Add: a re-scanned edit -> Run tests on my changes (fake, clean) -> C-S2 -> Ready for
handoff -> HANDED_OFF.

## Work test (for `docs/build-work-test.md`)

1. Approach with design choices: answer in the card, use Back once, press Answer later, open the
   Approach tab, reopen and Finish. One "Your answers:" message; the plan settles once.
2. Workspace start with a remembered folder: "Use /<name>" is the dark button.
3. After the build with Should fix items: only Re-scan and Get help. Re-scan with no edits:
   "No changes made". Accept the findings on the Tests tab: Ready for handoff appears.
4. Edit a planned file, press Ready for handoff: "Your edits found". Run tests on my changes,
   read the result, then press Ready for handoff again: handed off.
5. Edit a file, Re-scan, Discard my changes: the preview names the file; the folder is back to the
   tested text.

## Decisions (decided 13 Dec 15:32, Gian gave full authority; defaults taken)

| # | Question | Decision |
|---|---|---|
| D1 | Do the Refine lane choice ("Change what it does / Change how it's built / It's not working as agreed", with a Suggested tag) and the Enhance switch offer ("Switch to Enhance or fix / No, this is new") also move to the card? | **No.** They pick which path the request takes (an action), not an answer the AI needs to build the plan. Can be a later fix |
| #148 | After the developer's own edits fail, do the three R3 buttons and the Must fix note stay? (plan review F2) | **Middle option** (Gian 18:37): keep Fix my edit and My edit is right, remove I'll fix it myself, merge the note into the one line. Written as C-S1b; test G17-24 |
| D2 | After an AI rebuild (Fix it, a lane, a typed change), is Restore an earlier version shown? | **Yes**, when more than one tested version exists: an AI rebuild can make things worse, and Restore is how to go back. Written into C5; test G17-23 |

## Out of scope

- The Tests tab contradiction seen with the fake Tester (check 3 says `upload_validator.py` was not
  changed while the Build tab shows it written). Recheck at work with a real model first.
- Changing which questions the AI asks, their wording, or how answers are stored for Understand.
- Any change to the Tester, the findings themselves, the PR summary or the Inbox.
