# Fix G19: a plan is never thrown away over a list that is too long (work test W14-1)

Version 1.0 APPROVED, 14 Dec 2026 18:29 SGT (Gian: "Yes please... Make this a priority").
Source: `claude/work-test-2026-12-14-findings.md` W14-1. **Priority: next after G18.**

Branch `phase-g-fix-19`, cut from the newest `origin/auto/phases-7-10` (G17 merged there, PR #149).
Builder: commit this spec as `specs/fix-g-19.md` first. Normal build: plan with `## Steps`, plan
review, small steps with tests, code review (max 3 rounds, results in the plan), full pytest, ruff,
smoke check. Commit subjects "G19 step N". PR into `auto/phases-7-10`; the chief merges.
**G13 Part 0 (Z1 to Z5) applies word for word.** Characterisation tests first for `cut_reply`,
`parse_reply` and `plain_shape_problems` as they are today.

## What happened at work (14 Dec, real on-prem model)

Request CVDA-2026-0023, Discover found 3 hits. Approach failed twice in a row with "The reply has
the wrong shape: A field of file 1 has too many entries. Press Try again." Try again gave the same.
The developer is stuck: Approach has no other way forward.

## Cause (from the code)

1. `PlannedFile.reuses` allows at most 3 hit numbers (`REUSE_COUNT_LIMIT = 3`). The model put more
   than 3 in file 1. With 3 hits that means repeats or made-up numbers.
2. `cut_reply` (G7: "over-long text is cut, never refused") cuts text only, not lists, so Pydantic
   refuses the whole plan.
3. The prompt (`src/data/da_approach_prompt.md`) never states the list limits.
4. `_FIELDS` in `da_approach_reasons.py` has no entry for `reuses`, so the message says "A field".
   The same words are the retry note, so the model cannot fix it on attempt 2 (`MAX_ATTEMPTS = 2`).

## What we build

| # | Piece |
|---|---|
| L1 | **Clean `reuses` before the shape check** (in `cut_reply`, or a sibling `clean_lists` called right after it). Per file: keep only whole numbers, drop repeats (first one wins, order kept), keep at most `REUSE_COUNT_LIMIT`. Numbers dropped for the cap are recorded in the audit with the approach version (`reuses_trimmed`: file path and dropped numbers). Never reject a plan for this |
| L2 | **Drop exact repeats in every other list of the reply before the shape check:** `libraries` (same name, case kept from the first), `reuse_decisions` (same `hit_id` and same decision: keep the first; same `hit_id` with different decisions stays, the existing check reports it), `needs_people` (same path), `files` (same path and action). Repeats are never meaningful, so this loses nothing |
| L3 | **Lists where dropping would lose meaning stay refused, with a clear message:** too many files (`FILE_COUNT_LIMIT`), needs_people, design choices, design options, libraries after L2, reuse decisions after L2. These keep today's rejection, but with the words of L5 |
| L4 | **Made-up hit numbers** are still caught by the existing app check in `da_approach_checks.py` ("reuses hit N, which Discover did not find"). L1 does not remove unknown numbers: that check names them, and the retry note tells the model |
| L5 | **Plain, named messages.** `_FIELDS` gets every list and field name of the reply that it lacks (at least `reuses` -> "the reused findings", `libraries` -> "the library list", `files` -> "the file list", `needs_people` -> "the list of changes for a person", `reuse_decisions` -> "the reuse decisions", `design_choices` -> "the design questions", `options` -> "the options"). A too-many message also gives the limit: "The reused findings of file 1 has more than 3 entries." No message may say "A field" (test: every field name of `ApproachReply` and its parts maps to words) |
| L6 | **The retry note uses the L5 words**, so attempt 2 knows what to change |
| L7 | **The prompt states the limits** in the Rules list, taken from the constants (not typed by hand): reuses at most 3 per file, no repeats; files at most 12; needs_people at most 5; design questions at most 3 with 2 or 3 options; libraries at most 12; reuse decisions at most 10, one per hit. A test reads the prompt and checks each number equals its constant |
| L8 | **Same check for the other generators that return lists, read-only first.** The plan lists every place where a model reply is validated with list limits (Understand, Tester test plan, Refine, Enhance). For each: does a too-long or repeated list reject the whole reply? Fix only Approach in G19; write the others in `specs/parked-items.md` with what was found, for Gian to decide |

## Acceptance

| ID | Given / When / Then |
|---|---|
| G19-1 | Given a fake reply with file 1 `reuses: [1, 1, 2, 3, 2]` and hits 1 to 3, then the plan is accepted with `reuses: [1, 2, 3]`; no problem is shown |
| G19-2 | Given `reuses: [1, 2, 3, 4, 5]` with hits 1 to 5, then the plan is accepted with `[1, 2, 3]` and the audit has `reuses_trimmed` naming the file and 4, 5 |
| G19-3 | Given `reuses: [1, 9]` with hits 1 to 3, then the existing check names hit 9 and the retry note names it; no shape error |
| G19-4 | Given `reuses: ["2", 1.0, "x"]`, then non-whole numbers are dropped and the plan is checked as `[1]` (or the plan names what it keeps, with a test) |
| G19-5 | Given `libraries: ["pandas", "pandas", "openpyxl"]`, then accepted as `["pandas", "openpyxl"]` |
| G19-6 | Given 13 different files, then the plan is refused with "The file list has more than 12 entries." and the retry note says the same |
| G19-7 | No problem text from `plain_shape_problems` contains "A field" for any field of `ApproachReply` (parametrised over the model's fields) |
| G19-8 | The prompt's stated limits equal the constants (L7) |
| G19-9 | The W14-1 case end to end with a scripted fake reply that has 5 `reuses` on file 1: Approach reaches review (or choices) with no "I couldn't make a plan" |
| G19-10 | `specs/parked-items.md` has the L8 survey rows |
| G19-11 | Characterisation tests for `cut_reply`, `parse_reply`, `plain_shape_problems` still pass, except those the plan names as changed on purpose |

## Work test (for `docs/build-work-test.md`)

At work with the real model: redo CVDA-2026-0023 (or a new request with the same text) through
Discover and Approach. Approach shows a plan. If a list was trimmed, the Audit tab shows
`reuses_trimmed`.

## Out of scope

Raising any limit; changing Discover, the Tester or the file-count rule (D-C); the other generators
beyond the L8 survey.
