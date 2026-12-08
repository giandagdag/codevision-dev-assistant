# Fix G13 Part 7: the question popup flow is complete and tested end to end

Addendum to `specs/fix-g-13.md`, APPROVED 8 Dec 2026 11:30 SGT (Gian's work test of 8 Dec, request
CVDA-2026-0017 "Voting eligibility age check", and his ask: "make sure the process flow is intact and
correct"). Same branch `phase-g-fix-13`. Builder: commit this file as `specs/fix-g-13-part-7.md`,
add steps 9d to 9h to the plan (after step 9c, before step 10), and build them together with Part 2
(same files). Part 0 (Z1 to Z5) applies. G13 Part 2 (Q1 to Q5) still stands.

## Screens and flows this touches
The question popup (every kind and option), the consolidated "Your answers" message, the gap check,
the Build step buttons (Build and Change folder). Saved data: sessions with answers saved before this
addendum still read (old-data pack row: a gap answered with an own Given/when/then text).

## Why (8 Dec)

| ID | What Gian saw | Cause (read in code 8 Dec) |
|---|---|---|
| W8-1 | Gap "Is there a maximum age limit?", option My own answer, text "When input is a very large number, it will be accepted. No validation on the maximum age limit." Finish refused: "Please write your answer as: Given ..., when ..., then ..." | `da_question_popup.answer_problem` refuses an own gap answer that is not Given/when/then (`OWN_GAP_FORMAT`). Developers answer in plain sentences |
| W8-2 | The same gap was asked again although answered one round before (Gap 3, input 200 -> ELIGIBLE, now AC-10) and "ages significantly higher than typical human limits" is out of scope | G12 Q6 compares words only (60%); "very large number" vs "very large (e.g., 200)" falls under 60%. Numbers in the Given part and out-of-scope lines are not compared |
| W8-3 | The tool's own Recommended suggestion added AC-8 "then the output is 'ELIGIBLE for VOTING' or 'INPUT MUST BE A NUMERIC VALUE'" (either/or) | The gap suggestion is not checked; G12 Q7's plain check catches " or return " / " or raise " only, not two quoted outputs joined by "or" |
| W8-4 | Once, a question showed with no option buttons; F5 fixed it (no photo) | Unknown. A question with an empty option list can be drawn |
| W8-5 | Build and Change folder: Change folder comes first and looks as strong as Build | Layout |

## Pieces

| # | Piece |
|---|---|
| P7-1 | **Own answers in plain words (W8-1).** Remove the Given/when/then refusal (`OWN_GAP_FORMAT`). An own answer of at least 10 characters is accepted for every kind. For a gap: when the text already reads Given/when/then it is the criterion; otherwise the existing one Understand AI call that applies all answers (G12 F1) turns it into one criterion, or into "Not needed: <answer>" when the answer says no check or no change is wanted (here: no maximum age check). The "Your answers" line shows the result: "Gap 3: <your words> -> AC-11: Given ..., when ..., then ..." or "-> Not needed: <your words>". If the AI reply cannot be read, the answer is kept as a Not needed reason and the chat says so once; never a refusal |
| P7-2 | **A suggestion is never either/or (W8-3).** Plain code flags a Then part with two quoted outputs joined by "or" (`'X' or 'Y'`) as either/or, in criteria (G12 Q7 conflict, as today) **and** in the tool's own suggestions (gap suggestions, suggested wordings, L7 auto rewording). An either/or suggestion is shown without a Recommended option and with the line "This suggestion gives two possible results. Pick one, or write your own." Prompt line for the gap and rule checks: "Suggest one exact result. Never 'X or Y'." |
| P7-3 | **An answered or covered gap is not asked again (W8-2).** Before a gap becomes a question, drop it when (a) a criterion's Given part holds a value of the same kind the gap names (a number above, below or equal to the gap's example covers "very large number"; a quoted text covers "a string"; None, empty and negative by name), (b) it matches an out-of-scope line (G12 Q6 compare plus the same number rule), or (c) it is a gap answered in this request (Q6 as today). Dropped gaps are counted in the log, never the AI text |
| P7-4 | **No question without buttons (W8-4).** A question is never drawn with fewer than its kind's options. When the option list would be empty or the draw fails, the popup still shows My own answer and I need help, and logs one line with the request ID, the question kind and a `DA-E-xxxx` code (never AI text). Back, Next and Finish are always drawn |
| P7-5 | **Flow test matrix (Gian: "make sure the process flow is intact").** One Playwright test file runs the popup end to end on fake data for every question kind (conflict, LOGIC conflict, gap, decision, purpose, design advice, package) and every option of that kind (Recommended untouched, another option, My own answer in plain words, Not needed with a reason, Ask a senior, I need help). Each run checks: all options and Back/Next/Finish are drawn; the answer is kept on Back and Next; closing and reopening resumes at the same question; F5 resumes; Finish sends exactly one "Your answers" message; Send is disabled until then and works after. A callback-level test covers the same matrix without a browser. These tests join the G12 R4 gate (CI on every PR, never parked without needs-gian) |
| P7-6 | **Build first (W8-5).** On the Build step, **Build** is the first button and the main (filled) style. **Change folder** comes after it in a light, secondary style (outline or subtle), because a folder is already chosen. Reconnect keeps its place. Labels unchanged |

## Acceptance

| ID | Given / When / Then |
|---|---|
| P7-a | Given the W8-1 gap and own answer, when Finish is pressed, then it is accepted and the Your answers line shows "-> Not needed: <answer>" (fake AI) |
| P7-b | Given an own gap answer "a string number like '18' is accepted as 18" (fake AI), then a new criterion with one result is added |
| P7-c | Given a gap suggestion "then 'A' or 'B'", then the question has no Recommended option and shows the two-results line; given a criterion with "'A' or 'B'", a conflict is raised |
| P7-d | Given AC-10 "input age is 200" and a new gap "input is a very large number", then the gap is dropped; given out of scope "ages significantly higher than typical human limits", the same |
| P7-e | Given a question whose option list comes back empty, then My own answer, I need help, Back, Next and Finish show and a DA-E line is logged |
| P7-f | The P7-5 matrix passes in the browser and at callback level |
| P7-g | Given the Build step with a folder chosen, then Build is first and filled, Change folder second and light |
| P7-h | G12 Q-1 to Q-8 and G13 Z2 pinned tests still pass |

## Work test
Voting eligibility again: answer the maximum-age gap with a plain sentence; check that the same gap does
not come back; check that no suggestion says "X or Y"; walk every question with Back and Next, close and
reopen the popup, press F5 in the middle; on Build, Build comes first.
