# Fix G35 plan: read a code fence that is glued to the end of a sentence

Spec: `specs/fix-g-35.md`. Branch `phase-g-fix-35`, cut from `origin/main` at 59b3064 (G34 is merged,
PR #217). PR goes into `main`. One step, commit subject "G35 step 1". Z1 to Z5 of G13 Part 0 apply.

## Checks at branch start

**Z1, green before the start:** see Results. No code changes before every batch is counted there. If one
is red: stop and open `needs-gian`. The G12 safety net is in the `test_da_[g-q]*` batch. Batch 5 is run
as `test_da_[r-z]*` (split again if it hits the time limit) and `test_d[!a]*`, because its other patterns
match no file (same as G34).

**Panel check against the code.** The message "I could not write tests from your plan." exists
(`da_build_flow.py:148`, shown with its reason at `da_build_flow.py:958` and raised in
`da_build_loop.py:389, 568, 585, 596, 740`). No screen file changes, so every label and button stays.

**Z2, what already pins today's behaviour.** `test_da_g33_characterise.py:161-176` and
`test_da_build_checks.py:586-637` (think blocks, one whole fence, plain code, text around a fence,
cut-off reply, edit blocks). New tests that must also pass on the untouched code, because they pin shapes
that work today: T5, T6, and the "still the same" shapes listed under Tests.

## Touch list (Z3)

`CLAUDE.md` (Current phase), `src/agents/da_build_checks.py` (the fence patterns and `clean_code_reply`
only), `tests/test_da_build_checks.py`, `tests/test_da_build_agent.py`, `specs/parked-items.md` (one row,
G35-a), this plan. **Not in any commit:** `docs/g16-card-*.png` (a browser test rewrites them),
`ops/work_queue.json` and the stray `specs/parked-items.md.add`.

## Step 1

1. `CLAUDE.md` Current phase: G35 in progress; G34 (PR #217) and G32 as the two merged fixes; G33 goes.
2. Red first: write the tests below, run the two test files, paste the failures here.
3. **F1.** Today's pattern stays as `_CODE_FENCE_LINE` (a fence that starts a line). `_CODE_FENCE_ANY`
   becomes the same pattern with an optional "sentence before the fence" part. It accepts an opening
   fence after other text when the fence is the last thing on its line. Three limits keep replies that
   are read well today the same (G35-3):
   - The sentence starts at the left edge. Text inside a docstring or a YAML block is indented, and a
     file sent with no outer fence must not be cut down to an example inside it.
   - The sentence holds no earlier fence on that line, so the end of "I use ```x```" is not an opening.
   - What follows the glued fence is not another opening: not a fence straight after it or after blank
     lines only (an empty block), and the next fence is not one with a language word at the start of a line. So "I end with
     ```" followed by a proper block still gives the proper block.
   The closing fence part of the pattern is not touched, and the last block still wins.
4. **F2.** When `_CODE_FENCE` matches and a line inside starts with a fence (left edge): keep the whole
   inside if `ast.parse` accepts it, else take the last block that `_CODE_FENCE_ANY` finds in the **full
   reply** (not in the inside, where the first block has lost its opening fence). No block found, for
   example with Windows line endings: keep the whole inside, as today.
5. **F3.** A reply holding `<<<<<<< FIND` is never searched for blocks, now in the F2 branch as well.
   Without this, a reply with two fenced edit blocks would lose its first edit.
6. **F3, plain Python with no outer fence.** When `ast.parse` accepts the whole reply, only today's
   `_CODE_FENCE_LINE` is used, never the glued form. A module docstring line such as `"""Example: ```json`
   starts at the left edge, works today, and F1 would cut it. The result for plain Python is therefore
   exactly today's, G33-a point 1 included (it stays parked). A fence outside a string or comment is
   never valid Python, so a reply with a sentence and a glued block is never held back by this check.

**Callers** of `clean_code_reply` (the signature and return type do not change):
- `da_build_agent.py:531` (`write_tests`) and `:573` (`write_code`): no change, covered by T7.
- `da_code_tests.py:227`: no change, same reply shapes as `write_tests`.
- `da_code_judge.py:49`: no change in that file. It calls it only for a reply that starts with a fence.
  One fenced JSON gives the same result as today. Two fenced JSON blocks fail today and now give the
  last one, which is what F2 wants.
- `da_build_checks.py:761` (`parse_edit_blocks`, used by `da_build_agent.py:568`): no change. A reply with edit blocks is returned as today.
- Tests: `test_da_build_checks.py:586-607`, `test_da_g33_characterise.py:170-176`: none may be edited.
- `_CODE_FENCE` and `_CODE_FENCE_ANY` are used only inside `clean_code_reply` (the name `_CODE_FENCE` in
  `da_understand_checks.py` is a different constant).

**Tests** (made-up text, sentences hold U+2014):

| Test | File | Must fail on today's code |
|---|---|---|
| T1 glued with `python`, no language word, space before the fence | build checks | yes |
| T2 the same with text after the closing fence | build checks | yes |
| T3 text, a draft block, then a glued final block | build checks | yes |
| T4 two blocks, the first at the very top, second glued and second normal | build checks | yes |
| T5 one whole fenced file whose docstring holds a fenced example at the left edge | build checks | no, pins today |
| T6 cut-off reply (normal and glued), edit blocks, two fenced edit blocks | build checks | no, pins today |
| Same as today: plain Python with an indented or a glued fence in its docstring, plain YAML with a fenced example, inline "```x```" at a line end before a block, a sentence ending in a bare fence before a proper block (with and without a language word, with and without a blank line between), two blocks with Windows line endings | build checks | no, pins today |
| T7 `write_tests` and `write_code` with the T1 shape: `attempts == 1` and only the code comes back | build agent | yes |

7. Green: the two test files, then Z4 and G35-4: the full batches (with the G12 safety net), ruff, smoke
   check. Then code review with the Z5 question, and the PR with `chief_tick.py pr`.

## Known limits (parked as G35-a, and in the PR body)
- From F2: a Markdown file, or Python with a syntax error, sent as one whole fence with left-edge fenced
  examples inside does not parse, so its last example is used. Today the whole file comes back.
- From F1: a file that is not Python, or Python with a syntax error, sent with no outer fence, with a
  left-edge line that ends in an opening fence, is cut to that block. It looks the same as a sentence.
- From F1: a sentence that ends in a bare fence without meaning it, then a line of text, then a block
  whose fence has no language word: the text between is read as the code. The fences cannot tell.
- From F1 and "the last block still wins": an extra block glued to a sentence **after** the real code, for
  example "Run it: ```bash" with a command, is now taken as the answer. Before G35 the real code came back.
  An extra block whose fence is on its own line was already taken before G35. A later line that only ends
  in a bare fence, then text and one more fence, does the same.
- As today: a glued `python` block whose docstring holds a left-edge `python` example gives only the example.
- As today: an indented sentence (a list item, for example) before a glued fence, and a glued fence with
  Windows line endings, are not read.

## Results
- **Z1 baseline** (untouched source, 22 Dec): `tests/ops` 735 passed; `test_da_a*` 928 passed, 1 skipped;
  `test_da_[b-f]*` 1039 passed, 2 xpassed; `test_da_[g-q]*` 1595 passed, 1 skipped; `test_da_[t-z]*` 621
  passed; `test_d[!a]*` 120 passed. The `test_da_[r-z]*` run (1728 collected) hit the background time limit
  at about 96 percent: all its `[r-s]` files had finished and it showed no failure, but it printed no total.
  Its last few files (`t` to `z`) are covered by the separate `[t-z]` run above. The two test files with
  the new G35 tests were changed only after their own batch had finished.
- **Red first** (untouched source, `pytest` on the two test files with `-k g35`): 16 failed, 11 passed. The
  16 are exactly the T1, T2, T3, T4 and T7 cases; the 11 that pass are the "pins today" rows. Sample:
  `AssertionError: assert 'The empty li...nx = 1\n```\n' == 'x = 1\n'` (T1, the sentence stays in the code).
- **Green after the change:** the two test files 137 passed; with the G33, code test and judge files 214
  passed. Ruff clean.
- **Full batches on b936f1c** (22 to 23 Dec): `tests/ops` 735 passed; `test_da_a*` 928 passed, 1 skipped;
  `test_da_[b-f]*` 1066 passed, 2 xpassed (the 27 new tests are here); `test_da_[g-q]*` 1595 passed, 1
  skipped (the G12 safety net is in this one); `test_da_[r-s]*` 1107 passed; `test_da_[t-z]*` 621 passed;
  `test_d[!a]*` 120 passed. Total 6172 passed, 2 skipped, 2 xpassed, 0 failed. Ruff clean, smoke check
  passed.
- **Code review round 1 (23 Dec): 1 Must fix, 1 Should fix, 3 FYI.** Must fix: `_is_python` caught only
  `SyntaxError`, so half an emoji (`UnicodeEncodeError`) or a very long line of dashes (`MemoryError`) in the
  reply raised an error, where the old reader returned the code. Red first: the new test
  `test_g35_3_text_that_python_cannot_even_parse_does_not_crash` failed in both cases (2 failed, those two
  errors); fixed by catching them. Should fix: two more shapes added to the known limits and to G35-a. FYIs:
  the docstring example is added to the limits; the pattern is slow only on extreme replies (1.9 s for
  28,000 characters of unclosed glued fences), not changed. The spec asks for one code review, so no
  second round was run on this repair.
- **Final batches on 36cb435 (all code, G35-4, 23 Dec):** `tests/ops` 735 passed; `test_da_a*` 928 passed, 1
  skipped; `test_da_[b-f]*` 1068 passed, 2 xpassed; `test_da_[g-q]*` 1595 passed, 1 skipped;
  `test_da_[r-s]*` 1107 passed; `test_da_[t-z]*` 621 passed; `test_d[!a]*` 120 passed. Total 6174 passed, 2
  skipped, 2 xpassed, 0 failed. Ruff clean, smoke check passed.
- Plan review round 1: 1 Must fix (plain Python with a line-start fence in its docstring changed, which
  the spec does not name), fixed in item 6. Both Should fix (bare fence, no block found) and the FYIs taken.
- Plan review round 2: APPROVED, 0 Must fix. Its Should fix (a blank line after a bare fence) and FYIs taken.
