# Fix G36: room for 20 criteria, and gap cards that work when the list is full

Version 1.1 APPROVED, 22 Dec 2026 SGT (1.1: the AI writes the merge, Gian's request 22 Dec 15:54). From Gian's work test of 22 Dec, finding 7 (a detailed finding,
so no Assumptions questions). Choices made by Claude chat are marked **(chat)**; Gian can change them
before the build starts.

**Lane: full.** **Queued after Fix G35.** Branch `phase-g-fix-36`, cut from the newest `origin/main`.
Builder: commit this spec as `specs/fix-g-36.md` first. Normal build: plan with `## Steps`, plan
review, small steps with tests, code review (max 3 rounds, results in the plan), full pytest, ruff,
smoke check, screenshots. Commit subjects "G36 step N". PR into `main`; the chief merges. **G13 Part 0
(Z1 to Z5) applies word for word**: no working function may break.

**Public repo rule:** made-up requests only in tests, screenshots, PR and issues.

## 0. Goal

The lists hold 20 items. When a list is full, the card that needs the room says so, and offers a way
to go on. Finish never refuses an answer that its own card accepted.

## 1. Code facts (read 22 Dec at 303805f, the G32 branch)

- `LIST_LENGTH_LIMIT = 12` (`src/pydantic_classes/da_request_record_models.py`) limits the criteria,
  assumptions and every `ShortList` (flow, in scope, out of scope, constraints, references).
- `da_understand_rules.with_gap_criterion` raises `NO_CRITERION_MESSAGE` for two different reasons: the
  text is not "Given ..., when ..., then ...", **or** the list is full.
- `da_understand_answers.popup_next` test-builds the record (`_build`) only on the **last** question. So
  a full list shows up on the last card, not on the card that caused it.
- "Not needed" adds a line to out of scope, so gap answers fill that list too. When it is full:
  `NO_ROOM_MESSAGE`, in `_apply_gap`, `da_understand_flow.py` and `da_refine_rules.py`.
- `keep_real_gaps` already treats a gap as answered when a **decision** names it. `record.decisions` has
  no length limit.
- An own answer in plain words becomes a criterion only at Finish (one AI call), so today's test build
  cannot see that it needs a place.
- `_with_replaced` keeps the old result of a criterion whose "then" changed (G13 L2).
- The Tester's plan holds at most 30 cases (`TEST_COUNT_LIMIT`), with 1 to 3 per criterion. A longer
  plan is refused whole (parked item G19-b).
- Trial with the limit at 20: 1,546 related tests passed and 3 failed. All 3 have 12 written in them:
  `test_da_refine_checks.py`, `test_da_request_record_models.py`, `test_da_understand_checks.py`.

## 2. Pieces

### Part A. The limit is 20

| # | Piece |
|---|---|
| A1 | `LIST_LENGTH_LIMIT = 20`. It stays a code constant, not an Admin setting |
| A2 | `src/data/da_understand_prompt.md`, both "up to 12" lines (65 and 82): the number is filled in from the constant with a marker, like the other markers there, so the two can never differ again **(chat)** |
| A3 | The 3 tests use the constant, not a number. Also the comment in `da_refine_checks.py::_criteria_problems` and the README line "lists 12 items of 300" |
| A4 | **(chat)** `src/data/da_test_plan_prompt.md`: add "Cover every criterion once first. Add second and third cases only while the total stays within 30." Without it, 20 criteria make a refused plan more likely. The limit of 30 stays |

### Part B. The right message on the right card

| # | Piece |
|---|---|
| B1 | Two reasons, two messages. Bad text: `NO_CRITERION_MESSAGE` as today. Full list: "The acceptance criteria list is full (20 of 20). Replace or merge a criterion, or choose Not needed." The number comes from the constant |
| B2 | `popup_next` test-builds the answers up to and including the current card at **every** Next, not only the last. A problem is shown on that card and nothing is saved |
| B3 | In that test build, an own answer in plain words counts as **one place**, because it may become a criterion at Finish |
| B4 | If going Back and changing an answer makes a later saved answer impossible, Finish opens **that** card with its message, instead of showing it on the last card |

### Part C. A gap card when the criteria list is full

"Full" is counted after the answers on the earlier cards. So with one place left and two gaps, the
second card already shows the full-list choices.

| # | Piece |
|---|---|
| C1 | The card shows the line "The list is full (20 of 20)." "Add the suggested criterion" and "My own answer" are not offered. The limit-value gap keeps "My own answer", because it goes into the inputs |
| C2 | **Replace a criterion:** a dropdown of the current criteria (ID and short text), and a text box filled with the suggested criterion. Next puts that text in place of the picked one, with the same ID |
| C3 | **Merge with a criterion: the AI does it.** When the developer picks Merge, one AI call gets the gap, its suggested criterion and the criteria that can be picked. It returns the ID that fits best and the joined "Given ..., when ..., then ...". The card shows the old text and the joined text. **The developer reads it and presses Next; no typing is needed.** He can still edit the text, or pick another criterion in the dropdown, which asks the AI again for that one. Nothing is saved before Next, because the tests are written from this sentence |
| C3a | **(chat)** Plain checks on the AI's text before it is shown: the ID is in the list; the three parts are there and fit the length limit; every number and quoted value of both criteria is still in it; one clear result (the either/or check). If it fails, retry once with the reason |
| C3b | **(chat)** The AI may answer "no good match" (different results cannot share one criterion). The card then says "None of the criteria fits a merge. Replace one, or choose Not needed." |
| C3c | **(chat)** The call fails, or both tries are refused: the card says "The AI could not merge these. Edit the text yourself, or choose another answer." and the box holds the picked criterion, or the first one in the list. The developer is never stuck |
| C3d | **(chat)** The call runs with no database lock held, uses the Understand model, and reads the reply with the G33 reader. While it runs, the card shows "Merging..." and Next is disabled. The prompt is a new file `src/data/da_merge_criteria_prompt.md`; the fake provider gets a scripted answer |
| C4 | Both need "Given ..., when ..., then ...". The checks that new criteria get today (either/or wording, repeats, vague "then") apply |
| C5 | The dropdown shows the list as it is after the earlier cards. A criterion added, replaced or merged on an earlier card cannot be picked again |
| C6 | Replace keeps at least one success criterion: picking the last one shows "AC-n is the only success case. Pick another one." |
| C7 | After Replace or Merge, the old result of that ID is removed from `replaced_results`. Otherwise the check says "Two checks disagree" about a criterion that is gone |
| C8 | The answer keeps the picked ID in a new `QuestionAnswer` field with an empty default. The chat line reads "Gap n → Replaced AC-n: ..." or "Gap n → Merged into AC-n: ...". One audit line for each |

### Part D. Fewer questions when the list is full

| # | Piece |
|---|---|
| D1 | List full when the check runs: at most **2** gaps are asked **(chat)**, each with the Part C choices |
| D2 | After that one round, later checks ask no new gaps while the list stays full. One chat line names what was left out: "The criteria list is full, so I did not ask about: <cases>." These do not block Confirm **(chat)** |
| D3 | When the list has room again, gaps are asked as normal. The round is remembered on the session, in a field with a default |

### Part E. Out of scope is full

| # | Piece |
|---|---|
| E1 | "Not needed" always works. With room: an out-of-scope line, as today. When full: a **decision** with the gap's question and "Not needed: <reason>" **(chat)**. It shows in the Summary, and the check does not ask again |
| E2 | The same in all three places: the question card, the older button path and Refine. `NO_ROOM_MESSAGE` goes if nothing uses it any more |

## 3. Steps (suggested)

1. Part A. 2. Part B. 3. Part E. 4. Part C, engine and the merge call. 5. Part C, card. 6. Part D, screenshots with
made-up data, full checks, code review, PR.

## 4. Tests

| # | Test |
|---|---|
| T1 | 20 criteria and 20 list items load; 21 are refused. The prompt text shows the constant's value |
| T2 | 19 criteria, two gaps: card 1 adds; card 2 shows the full-list choices |
| T3 | 20 criteria: Replace and Merge each give 20, the same ID, the new text, the chat line and the audit line |
| T3a | Merge, with a fake AI: a good answer is shown and nothing is saved before Next. A lost number, an unknown ID, an either/or result and an unreadable reply are each refused and retried once, then the C3c message shows. "No good match" shows the C3b message |
| T3b | Another criterion picked in the dropdown: the AI is asked again for that one, and an older answer that arrives late is ignored |
| T4 | Bad text and full list give two different messages, each on its own card, with nothing saved |
| T5 | Back, change an earlier answer, Finish: the card that no longer fits opens with its message |
| T6 | Plain-words own answers with one place left: the first is accepted, the second card shows the full-list choices, and Finish never refuses |
| T7 | Replace of the only success criterion is refused. The same criterion cannot be picked twice |
| T8 | After Replace, a later conflict on that ID is a normal question, not "Two checks disagree" |
| T9 | Full list: 2 gaps at most, then none, with the one chat line. Room again: gaps are asked |
| T10 | Out of scope full: Not needed saves a decision in all three places, and the next check does not ask again |
| T11 | A session and a record saved before G36 load and finish |
| T12 | Browser test at 1366 px: the dropdown and the text box work, and nothing overlaps |

## Screens and flows this touches

**Understand, question card (gap question)**

| Item | Mark |
|---|---|
| Question text, suggested criterion, Back, Next / Finish | stays |
| "Add the suggested criterion" | stays with room; not shown when full (C1) |
| "My own answer" and its box | stays with room; not shown when full, except the limit-value gap (C1) |
| "Not needed" and its reason box | stays; changes where it is saved when out of scope is full (E1) |
| "I need help" | stays |
| "The list is full (20 of 20)." | new (C1) |
| "Replace a criterion", "Merge with a criterion", with dropdown and text box | new (C2, C3) |
| "Merging...", the old and joined text, "no good match" and "could not merge" lines | new (C3 to C3d) |
| Red message line | changes: right reason, on the right card (B1 to B4) |
| Conflict, decision and advice cards | stays |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Understand, chat and Summary**

| Item | Mark |
|---|---|
| Every list, field and button | stays |
| Decisions list | changes (value only): may hold "Not needed" lines (E1) |
| "The criteria list is full, so I did not ask about: ..." | new (D2) |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

**Refine, version 2 check**

| Item | Mark |
|---|---|
| Every button | stays |
| "Not needed" when out of scope is full | changes: saves a decision instead of refusing (E2) |
| Add a criterion when the list is full | changes (value only): the full-list message (B1). No Replace or Merge here |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

## Saved data from older versions: what still reads it

- Records and sessions saved before G36 have at most 12 items and load as they are. New fields have
  empty defaults.
- **One way only:** a request saved with more than 12 items does not open in a version from before G36.
  Say so in the PR and the work-test notes.
- A question card open during the update keeps its saved answers.

## Protected folders

No step changes `ops/` or `.claude/`.

## Out of scope

- Raising the 30-case limit of the test plan, or cutting a plan that is too long (G19-a, G19-b).
- Replace and Merge in Refine. There the developer can already ask for a criterion to be changed.

## Acceptance criteria (Given / When / Then)

- G36-1 Given a record with 19 criteria, when one is added, then it is saved as the 20th.
- G36-2 Given 20 criteria and a real gap, when its card opens, then it offers Replace, Merge, Not needed
  and I need help, and says the list is full.
- G36-3 Given an answer that does not fit, when Next is pressed, then the message is on that card and
  gives the true reason.
- G36-4 Given every card accepted its answer, when Finish is pressed, then no card's answer is refused
  for room or wording.
- G36-5 Given a full out-of-scope list, when Not needed is chosen with a reason, then it is saved as a
  decision and the gap is not asked again.
- G36-6 Given a full criteria list after one gap round, when the check runs again, then it asks no new
  gap and names the cases it left out.
- G36-7 Given a full list, when Merge is picked, then the AI proposes the criterion and the joined text, and
  one press of Next saves it.
- G36-8 Given the AI call fails, when Merge is picked, then the developer can still finish the card.
- G36-9 Full pytest green, ruff clean, G12 safety net green, smoke check passes.

## Work-test lines for Gian (after merge)

1. Keep a copy of the database first. A request with more than 12 criteria does not open in the old
   version.
2. Open a request with many criteria and answer the gaps. "Add" works past 12.
3. If you reach 20: try Merge once. Check that the AI's sentence keeps both cases and every number, then
   press Next. Try Replace once too.
