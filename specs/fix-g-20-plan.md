# Fix G20 plan: keep CLAUDE.md under its size budget for good

Spec: `specs/fix-g-20.md`. Branch `phase-g-fix-20`, cut from `origin/auto/phases-7-10` (at ed82791, G19 merged as PR #156). PR into `auto/phases-7-10`.

## Facts found
- `CLAUDE.md` today: the "Current phase" section is one long paragraph on line 50 plus a short line 51 and a redesign note on lines 53 and 54. It lists G19 in progress, and G18, G17, G16 and Upgrade I as merged. G19 is now merged (PR #156), so the section is stale.
- Size test: `tests/ops/test_ops_status.py::test_claude_md_is_under_the_size_budget_and_has_the_auto_branch_rule` (limit 6000, unchanged).
- Part 0 (Z1 to Z5) of `specs/fix-g-13.md` applies. Z2 characterisation: the size test above already pins today's CLAUDE.md behaviour; no other behaviour is touched (only CLAUDE.md and one test file change).

## Design choices
- **How the new test counts fixes (P3):** the section "Current phase" runs from the line `## Current phase` to the next `## ` heading. Each fix gets its own bullet line starting with `- Fix `. The helper counts those lines and asserts 1 to 3. It does not depend on the wording of a line. The "at least 1" check stops a renamed heading from passing with 0.
- **Failing on 4 (G20-2):** the helper is `check_fix_lines(text)` and does the assert itself, so tests can feed it a string. One test runs it on the real file; others feed it the real text with a 4th bullet and with 0 bullets and expect `AssertionError`.
- **P1 line** goes in "How we work", as a new numbered item 9 after item 8 ("Commit and push..."), word for word from the spec. No other line in that section changes.
- **Touch list (Z3):** `CLAUDE.md` (P1 line and the Current phase section only), `tests/ops/test_ops_status.py` (one new helper and two new tests, existing test untouched), `specs/fix-g-20-plan.md`. Nothing else. `.claude/agents/builder.md` is not touched (P4).

## Z1 baseline (untouched branch, after the spec commit)
Filled in by step 1. Plan review: round 1 had 1 Must fix (update Current phase in the first step); fixed in this version.

| Batch | Pass | Fail | Skip |
|---|---|---|---|
| 1 `tests/ops` | 687 | 0 | 0 |
| 2 `test_da_a*` | 925 | 0 | 1 |
| 3 `test_da_[b-f]*` | 1036 (+2 xpassed) | 0 | 0 |
| 4 `test_da_[g-q]*` | 988 | 0 | 0 |
| 5 rest | 1823 | 0 | 0 |

Batch 5 note: the glob `tests/test_[!d]*.py` is refused by pytest ("path cannot contain [] parametrization"), and no file matches `test_[!d]*` or `test_da[!_]*` anyway. So batch 5 was run as `tests/test_da_[r-z]*.py` (1703 passed, 28 min) plus the 8 `tests/test_db_tbl_da_*.py` files (the `test_d[!a]*` match, 120 passed). Together they cover every test file once.

## Close-out evidence (after step 2, final code)
| Batch | Pass | Fail | Skip |
|---|---|---|---|
| 1 `tests/ops` | 689 (687 + 2 new) | 0 | 0 |
| 2 `test_da_a*` | 925 | 0 | 1 |
| 3 `test_da_[b-f]*` | 1036 (+2 xpassed) | 0 | 0 |
| 4 `test_da_[g-q]*` | 988 | 0 | 0 |
| 5 `test_da_[r-z]*` + 8 `test_db_tbl_da_*` | 1823 | 0 | 0 |

Ruff: "All checks passed!". Smoke check: "Smoke check passed." Step 1 ran only `tests/ops` (687 passed) after the CLAUDE.md edit, since no code reads that file; the full batches ran once on the final state.

Code review round 1: PASS, 0 Must fix. Should fix (batch counts in the plan) done here. Z5 answer: no behaviour change outside the spec.

## Size (G20-1)
Today (G19 line, untouched): 5,504 bytes. The P1 line adds about 230 bytes; the three one-line bullets replace the 370-byte paragraph at CLAUDE.md:50 with about 450 bytes. Target at most 5,800 bytes (measured after step 2: **5,563 bytes**, 437 under the budget).

## Steps (at most 3). Every commit is green; after every step all 5 batches run (Z4)
| # | Step | Proof |
|---|---|---|
| 1 | **Current phase first (CLAUDE.md rule 2) and Z1.** Run the 5 batches on the untouched branch, write counts above (red = stop, `needs-gian`). Then rewrite only the "Current phase" section (P2): `- Fix G20 (keep this file small): in progress, spec specs/fix-g-20.md, plan specs/fix-g-20-plan.md, branch phase-g-fix-20, PR into auto/phases-7-10`, `- Fix G19: merged, PR #156`, `- Fix G18: merged, PR #153`. Keep the sentence "Review my code (10b in the spec) comes later" as its own plain line under the bullets (not a `- Fix ` line), the line "(Phases 0 to 6 and Phase A are merged into main; ...)", the redesign paragraph and the phase table byte-for-byte. Drop the G17, G16, Upgrade I and older-fixes history (G17 is merged, PR #149). Re-run the batches | counts in plan; size test green; `git diff` touches only the Current phase section |
| 2 | **P1 and P3.** Add the P1 line as item 9 of "How we work", word for word from the spec. In `tests/ops/test_ops_status.py` add `check_fix_lines(text)` (finds the section, counts lines starting `- Fix `, asserts 1 to 3) and two tests: the real CLAUDE.md passes it; a copy of the real text with a 4th `- Fix ` bullet added makes it raise `AssertionError` (`pytest.raises`), and so does a copy with 0 (a paragraph instead of bullets). The existing size test stays unchanged. Write the byte count in the Size section | new tests green; size at most 5,800; diff of CLAUDE.md = P1 line plus Current phase section only (G20-3) |
| 3 | **Close-out evidence.** Ruff, smoke check, the 5 batches, G20-2 shown by the 4-bullet test. No code change unless a check fails | counts pasted in plan |

After step 3: code review (max 3 rounds, with the Z5 question), the full 5 batches, ruff, smoke check, PR body with the section "For the chat to add to builder.md" holding the one line: "When you update Current phase, follow the CLAUDE.md rule and keep at most 3 fixes."

## Acceptance map
| ID | Where proved |
|---|---|
| G20-1 | size test, byte count written after step 2 |
| G20-2 | the two new tests (real file at most 3; a copy with 4 counts as 4) |
| G20-3 | `git diff origin/auto/phases-7-10 -- CLAUDE.md` in the PR |
| G20-4 | full batches, ruff, smoke check pasted at the end |

## Risks
- The `- Fix ` marker is a convention. A writer who puts fixes in one paragraph gets a red test (the "at least 1" check), so the mistake is caught, not hidden. An in-progress Upgrade must also be written as a `- Fix ` bullet or the test goes red; the P1 line says "fix".
- Working tree has unrelated edits (`docs/g16-card-*.png`, `ops/work_queue.json`); they are not staged or committed here.
