# Fix G49: at most 5 gap questions for one request

Version 1.0 **APPROVED to build: Gian's ask of 28 Dec 2026 18:10 SGT** (from his first scorecard run at work). Detailed
ask, so no Assumptions questions. Points marked **(chat)** were added by Claude chat after reading the code and trying
it in a cloud copy, and told to Gian the same day.

**Lane: full** (logic, a prompt and the scorecard set).
**Branch `phase-g-fix-49`, cut from the newest `origin/main` after G48 is merged.** Builder: commit this spec as
`specs/fix-g-49.md` first. Plan with `## Steps`, plan review, small steps, code review (max 3 rounds, results in the
plan), ruff, smoke check. Commit subjects "G49 step N". PR into `main`; the chief merges.
Z2, Z3 and Z5 of G13 Part 0 apply. Tests run as in `builder.md`, "Full test run in batches" (twice per fix).

**Protected folders:** no step changes `ops/` or `.claude/`. **No new library. Public repo rule:** made-up data only.

## 0. Goal

Understand asks a developer at most 5 questions about missing cases, the most important first. It names the others in
one chat line and lets him go on.

## 1. Facts (read and tried 28 Dec at 2db88d5)

| # | Fact |
|---|---|
| F1 | At work, requests 1 and 2 ended as "Too many questions" after 12 answers. About 8 or 9 were gap questions |
| F2 | `GAP_LIMIT = 5` counts one check, not one request. Each answer adds a criterion, the check runs again and finds smaller gaps. `_gaps_to_ask` (`da_understand_flow.py`) stops only when the criteria list is full |
| F3 | Trial, an AI that finds 3 new gaps at every check: today it goes on until the list holds 20 criteria. With Part A it stops after 5, names the rest, and Confirm works |
| F4 | `session.answered_gaps` already keeps each answered gap case. "I need help" does not count as answered. The older buttons (`gap_not_needed` and its "add" partner) do not write to it |
| F5 | The limit question (G23 U4) has the fixed case `LIMIT_CASE` and comes first in the list. It takes one of the 5 places in `keep_real_gaps` |
| F6 | The rule check prompt does not say which cases were asked before, so the AI cannot follow Gian's point 3 without more information |
| F7 | The Refine check (version 2) calls the same rule check, but keeps its own gaps |
| F8 | In the scorecard, the first prepared answer with a trigger word in the question wins. So the order of the answers counts |

## 2. Pieces

### Part A. At most 5 for one request

| # | Piece |
|---|---|
| A1 | `REQUEST_GAP_LIMIT = 5`, next to `GAP_LIMIT`. A code constant. Room = 5 minus the gaps already answered for this request, without `LIMIT_CASE`. `_gaps_to_ask` keeps the first ones, in the order of the AI, whose prompt already says "most important first" |
| A2 | **(chat)** Every way to answer a gap counts: the card (Add, own answer, Replace, Merge, Not needed) and the older buttons (F4) |
| A3 | **Never counted and never left out:** rule conflicts, safety checks, senior questions, decisions, design advice and the limit question. The limit question comes on top of the 5, also when the criteria list is full and in the 5 of `keep_real_gaps` (F5). As today it is asked once: not again after an answer or "Not needed" |
| A4 | **(chat)** A gap with "I need help" waits for the senior. It is not counted, and a new gap never takes its place |
| A5 | **One chat line for what is left out:** "I asked 5 questions about missing cases, so I did not ask about: <cases>." It comes at the check that leaves them out. **(chat)** A case that was named once is not named again, also when only its wording changed: keep the named cases on the session, in a new field with an empty default, and compare them as `keep_real_gaps` does |
| A6 | Left-out cases do not block Confirm. They do not become criteria, assumptions or tests |
| A7 | G36 Part D stays: with a full list, one round of at most 2 gaps, then its own line. The stricter limit wins. Never both lines for one check: with a full list, the G36 line |

### Part B. The prompt

| # | Piece |
|---|---|
| B1 | `da_rule_check_prompt.md` gets a new block `{{info:asked_before}}` with the cases already answered, one on each line, or "(none)". They come from the AI and from people, so they stand between the G45 lines |
| B2 | New rule at "uncovered": "The developer already decided the cases under 'asked before'. Do not report a case that only refines one of them or the criterion that came from it, such as the exact value at a limit it already names. Report a case only when it is a different kind of input or situation." |
| B3 | The rule about a limit without a number stays word for word. The Refine check sends "(none)" |

### Part C. The scorecard test set (`da_scorecard_requests.json`)

Only triggers, answers and their order change. Requests, forms, key points, `look_for`, `forbidden` and contracts stay.
`MAX_ANSWERS = 12` stays. **(chat)** `set_number` goes to 2, so the page says itself that scores of set 1 cannot be
compared. The six builds and `checks_number` do not change.

EMPTY means these triggers: text is empty, empty text, source is empty, empty source, program is empty, empty program,
file is empty, empty file, no text, only spaces, recognisable, recognizable, not recogni.
Never the bare word "empty" or "is empty": the app's own line "Title is empty." would then get an error answer.

| No. | Change |
|---|---|
| 1 | "dynamic" answer: "Write the variable name with (dynamic) after it, for example WS-PGM (dynamic)." Unreadable answer: add EMPTY |
| 2 | Unreadable answer: add EMPTY |
| 3 | Unreadable answer: add EMPTY, and move it before "section" |
| 4, 19 | Unreadable answer: add file is empty, empty file, recognisable, recognizable, not recogni. Not "empty document": for the contract that is another case |
| 5 | Unreadable answer: add text is empty, empty text, xml is empty, empty xml, only spaces, no job in, no jobs in, without a job, without any job. "No dependency" answer: remove the trigger "none" (it also catches a question about the value None) |
| 6 | Three new answers before "nothing good". (a) question is empty, empty question, only spaces: "Do not search. Return an error text with the reason and an empty list." (b) low score, minimum score, score below, threshold, good enough: "A match with a score below 0.5 is not good. Leave it out." (c) search fail, search raises, search gives an error, search returns an error, index cannot, index is not: "Return an error text with the reason and an empty list." Remove low score and minimum score from the old answer. Without the number of the contract, the AI must ask again, as in number 1 |
| 7 | New answer before "fail": question is empty, empty question, only spaces: "Call no tool. Return an error text with the reason." Today "error" in such a question gives the answer about a failed tool |
| 8 | New last answer: not in the parser, unknown program, does not exist, not found, name is empty, empty name: "Return an error text that says the program is not in the parser results." |
| 9 | "merged" answer: remove the trigger "how should". It catches every question that starts that way |
| 10 | New answer before "no dependency": not xml, invalid, damaged, text is empty, empty text, xml is empty, empty xml: "Give the same error as today." "No dependency" answer: keep only no dependenc, without a dependenc, without dependenc. Today "show" and "none" also catch other questions |
| 12, 13 | Unreadable answer: add EMPTY, and move it to place 2. Today "what should" wins for "What should happen when the program is empty?" |
| 14 | New answer at place 2: not a word, cannot be read, damaged, corrupt, invalid, file is empty, empty file: "Return an error text that says the document cannot be read." |
| 15 | New last answer: not excel, not an excel, cannot be read, damaged, corrupt, invalid, file is empty, empty file: "Return an error text that says the file cannot be read." |
| 11, 16, 17, 18, 20 | Checked, no change |

These changes make the pretend developer answer what the contract says. They must not make it easier to pass: no key
point and no judge rule changes.

## 3. Screens and flows this touches

**Understand, question card**

| Item | Mark |
|---|---|
| Every question kind, option, text box, Back, Next, Finish | stays |
| Number of gap questions | changes (value only): at most 5 for one request, plus the limit question |

**Understand, chat, Summary and Confirm**

| Item | Mark |
|---|---|
| "I asked 5 questions about missing cases, so I did not ask about: ..." | new (A5) |
| "The criteria list is full, so I did not ask about: ..." | stays |
| Every list, field and button, Confirm included | stays |

**Admin, AI scorecard tab**

| Item | Mark |
|---|---|
| Every button and list | stays |
| Test set number | changes (value only): 2 |

**Refine, version 2 check:** stays.

Builder, plan step 1: check these lists against the code at the start of the branch. An item on that panel that is not
listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

## 4. Saved data from older versions: what still reads it

- A request saved before G49 loads as it is. Its answered gaps count. With 5 or more, no new gap is asked. Cards that
  are open now stay open until the next check.
- The new session field has an empty default.
- Saved scorecard runs of set 1 stay readable. The page already says why two sets are not compared.

## 5. Tests (red first, `tests/test_da_g49_gap_limit.py`)

- **G49-1** Given an AI that finds 3 new gaps at every check, when each is answered, then exactly 5 are asked, the chat
  names the others, and Confirm works.
- **G49-2** Given 3 answered gaps and a check that finds 5, then the first 2 are asked and the other 3 named at once.
- **G49-3** Given 5 answered gaps, when a check finds a rule conflict, a safety stop or a limit without a number, then
  each is still asked or acted on. After an answer, the limit question does not come back.
- **G49-4** Given answers by the card (each option) and by the older buttons, then each one counts once.
- **G49-5** Given "I need help" on a gap, then it is not counted, and later gaps do not push it out.
- **G49-6** Given two checks that leave out the same case, also reworded, then the chat names it once.
- **G49-7** Given a full criteria list, then G36 works as before, with one line for one check.
- **G49-8** Given answered gaps, then the prompt holds each case between the G45 lines, and the rule of B2 once. Refine
  sends "(none)".
- **G49-9** Given a request saved before G49, then it loads and finishes.
- **G49-10** Given these questions, then the prepared answer is the one of Part C: empty text, not recognisable and
  dynamic for 1; empty text for 2, 3 and 5; empty question and minimum score for 6; empty question with the word
  "error" for 7; not found for 8; a table with no rows for 9 (no prepared answer); invalid XML for 10; "What should
  happen when the program is empty?" for 12; invalid file for 13; not a Word document for 14; not an Excel file for 15.
- **G49-11** Given the scorecard with that same AI, when request 1 runs, then it ends agreed with 5 gap questions.

**Existing tests that change on purpose, and no others:**
- `test_da_g41_person.py`, `test_t3_the_limit_of_twelve_answers`: its AI finds a new gap each time, so it now ends after
  5. Keep the proof that 12 answers end a try, with questions that do not count as gaps. Its old AI goes to G49-11.
- `test_da_g41_set.py` and `test_da_g41_job.py`: the set number is 2.
- `test_da_g41_browser.py` and `test_da_g42_browser.py`: the earlier run they save gets set number 2, so the check
  "About the same" stays (added 29 Dec, Gian's answer to issue #247, Option A).
- The G45 prompt tests: the expected rule check prompt gets B1 and B2, and the new marker joins its list.
- A test that compares the app version or the "Current phase" lines.

Trial in the cloud (Part A without A2 to A6 in full, and Part C): the first two bullets were the only related tests that
failed because of the change.

## 6. Steps (suggested)

1. Part A with G49-1 to G49-7 and G49-9.
2. Part B with G49-8.
3. Part C with G49-10 and G49-11.
4. `APP_VERSION` to "G49" and "Current phase" in `CLAUDE.md`. Checks, code review, PR.

## 7. Acceptance

- G49-1 to G49-11 pass on the laptop and on GitHub. Full tests green, ruff clean, smoke check passes.
- `MAX_ANSWERS` is still 12.
- The PR holds the honest limits below.

## 8. Honest limits (also in the PR)

- A left-out case is a real case that nobody decided. The chat names it, but no criterion or test covers it, so the
  developer has to read that line.
- "Most important first" is the order of the AI. No code checks it.
- Other questions (conflicts, decisions, advice) still count in the scorecard limit of 12. A model that asks many of
  those can still end as "Too many questions".
- Known gap G49-a (Gian, 29 Dec, issue #247, Option A): older code still drops the question about a limit without a
  number when a criterion has a number of 100 or more in its Given. See `specs/parked-items.md`.

## 9. Work test by Gian (after G48 and G49 are both merged)

1. Download the new ZIP. Admin, AI scorecard: run the quick check on the same AI model.
2. It must reach **60 of 60** tries. In the app's window, a line that a save was refused is fine when the run goes on.
3. Requests **1 and 2** must not end as "Too many questions" in any of their 3 tries.
4. Open one try of request 1: at most 5 gap questions, plus one about a limit without a number.
5. Not right? Send the PDF of the run and the last lines of the app's window.

## 10. Not in this fix

Raising the limit of 12, an Admin setting for the 5, a button to ask the left-out cases later, and the Refine check.
