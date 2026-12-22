# Fix G35: read a code fence that is glued to the end of a sentence

Version 1.0 APPROVED, 22 Dec 2026 SGT. From Gian's work test of 22 Dec, finding 8 (a detailed finding,
so no Assumptions questions). Points marked **(chat)** were added by Claude chat.

**Lane: full, but tiny (1 step).** Gian asked for the quick fix lane. `CLAUDE.md` limits that lane to
screen-only work with no logic, and this changes how AI replies are read. So: short plan, plan review,
one code review.

**Queued after Fix G34, first of G35, G36, G37**, because it stops a build. Branch `phase-g-fix-35`,
cut from the newest `origin/main`. Builder: commit this spec as `specs/fix-g-35.md` first. Commit
subject "G35 step 1". PR into `main`; the chief merges. **G13 Part 0 (Z1 to Z5) applies word for
word**: no working function may break.

**Public repo rule:** made-up replies only in tests, PR and issues. No request ID, no real reply text.

## 0. Goal

A build no longer stops with "I could not write tests from your plan" when the AI's code was fine and
only the text around it was in the way.

## 1. Code facts (read and tried 22 Dec at 303805f, the G32 branch)

- `src/agents/da_build_checks.py::clean_code_reply` uses `_CODE_FENCE` (the whole reply is one fence)
  and `_CODE_FENCE_ANY` (a fence that starts a line; the last one wins).
- Callers: `write_tests` and `write_code` (`da_build_agent.py`), `da_code_tests.py`,
  `da_code_judge.py`, and `parse_edit_blocks`.
- Tried with made-up replies:

| Reply shape | Today |
|---|---|
| A sentence, then the opening fence on the same line | The sentence stays in the code: "invalid character" on line 1 |
| **(chat)** An earlier draft block, then the final block glued to a sentence | **The old draft is returned, with no error** |
| **(chat)** Two blocks, the first at the very top | Both blocks and the text between them come back as one piece |

- Trial change: letting `_CODE_FENCE_ANY` also match an opening fence after other text on the line
  fixed the first two shapes. All 183 tests in the build check, build agent, code test and G33 files
  passed.

## 2. Pieces

| # | Piece |
|---|---|
| F1 | `_CODE_FENCE_ANY` also accepts an opening fence that follows other text on the same line, with or without a space and a language word. The fence must still be the last thing on its line. The closing fence rule does not change. The last block still wins |
| F2 | **(chat)** When `_CODE_FENCE` matches but the text inside has a line that starts with a fence: keep the whole inside if it parses as Python (`ast.parse`), else use the last block from `_CODE_FENCE_ANY` |
| F3 | Not changed: think blocks, plain code with no fence, a reply cut off before the closing fence, FIND / REPLACE edit blocks |

## 3. Tests

| # | Test (made-up text, include U+2014 in the sentence) |
|---|---|
| T1 | Sentence + fence glued with `python`, with no language word, and with a space before the fence: only the code comes back |
| T2 | Same, with text after the closing fence |
| T3 | Draft block, then a glued final block: the final one comes back |
| T4 | Two blocks, the first at the very top, for both a glued and a normal second fence: the last one comes back |
| T5 | One whole fenced file whose docstring holds a fenced example: returned complete, as today |
| T6 | The cut-off reply and the edit-block reply: same result as today |
| T7 | `write_tests` and `write_code` with a fake client that sends the T1 shape: accepted on the first try |

## Screens and flows this touches

**Build and Test (messages only)**

| Item | Mark |
|---|---|
| "I could not write tests from your plan" and its reason line | stays (shown only when the code itself is bad) |
| Every button, tab and result label | stays |

Builder, plan step 1: check this list against the code at the start of the branch. An item on that panel that is not listed counts as stays. A listed item that does not exist: stop and write it in the plan before changing code.

## Saved data from older versions: what still reads it

Nothing saved changes. A request that stopped on this can be built again with its own button.

## Protected folders

No step changes `ops/` or `.claude/`.

## Out of scope

The JSON reader from G33 and the prompts. A prompt line cannot be relied on to stop this.

## Acceptance criteria (Given / When / Then)

- G35-1 Given a reply with a sentence and then an opening fence on the same line, when it is read, then
  only the code inside the fence is used.
- G35-2 Given a draft block and a later final block, when it is read, then the final block is used.
- G35-3 Given every reply shape that worked before, then the result is the same as before.
- G35-4 Full pytest green, ruff clean, G12 safety net green, smoke check passes.

## Work-test line for Gian (after merge)

Build the request that stopped on 22 Dec again. It should get past "write tests".
