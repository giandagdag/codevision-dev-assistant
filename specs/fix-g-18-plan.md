# Fix G18 plan: the capability map test is red

Spec: `specs/fix-g-18.md`. Branch `phase-g-fix-18`, cut from `auto/phases-7-10` at bcc2677 (PR #146
merge, G16), as Gian's start instruction said. The spec says "after G17 is merged"; G17 is not merged
yet. Open question Q2 (issue #152): also test on `phase-g-fix-17`, or wait for the G17 merge.

## R1 finding so far (the 13 Dec red does not reproduce on 14 Dec)

On this branch, home laptop (Windows), no code change:

| Run | Result |
|---|---|
| `pytest tests/test_da_admin_screens_browser.py -k capability_map_pictures` (alone) | 1 passed, 60 s |
| `pytest tests/test_da_admin_screens_browser.py` (whole file) | 8 passed, 152 s |
| `pytest tests/test_da_a*.py` (Z1 batch 2, 868 tests) | 867 passed, 1 skipped, 622 s |

Possible reasons for the 13 Dec red (not proven): G17 working-tree state ("before any G17 code" in
issue #147), a stale server on the test port, or a leftover index folder. CI history (last green and
first red) cannot be read by a worker: `gh run list` is blocked by the safety hook. WAITING #151.

## Steps (CLAUDE.md "Current phase" is updated to Fix G18 in step 0)

0. **Housekeeping.** Update "Current phase" in CLAUDE.md to Fix G18. Files: `CLAUDE.md` only.
1. **Z1 baseline (untouched branch).** Run the five batches from the worker rules and write the
   counts under Results. Batch 2 is done above; batches 1, 3, 4, 5 remain. No file touched.
2. **R1 capture.** Run the test alone once with the browser console and the network log written to
   `logs/` (a throw-away script under `logs/`, not committed), even when green, and write what was
   seen. If a bisect is needed later it ends with `git bisect reset` and makes no commit. No file
   touched in the repo.
3. **G18-3 hand check.** Start the app, open Admin, capability map, tap a bubble, click Open, and
   record whether the breadcrumb shows " > " and the next level draws. A worker can only script a
   browser run; Gian confirms by hand. Result written in the plan.
   This is the R2 test: it tells a product bug from a test bug.
4. **R2/R3 decision and fix (only if a red appears).** Z3 file list, to be filled when the cause is
   known; first suspect is the Upgrade I charter map route and CSP (7ce2731, 4f3ec65), keeping the
   sandbox and CSP. If nothing reproduces and Gian answers Q1 option A (#152), no code change: the PR
   carries the spec, this plan and the evidence. Full pytest (five batches) after each code change (Z4).
5. **R4 proof.** Five batches, `ruff check .`, smoke check, and the Upgrade I charter map tests
   (`pytest tests/test_da_charter_map_route.py tests/test_da_arch_map_browser.py`) as G18-4. The test must also be green in CI on the PR (checked with `gh pr checks`).
6. **Code review** (max 3 rounds), with the Z5 question word for word ("Does this change the behaviour of anything this spec does not
   name?", any yes is a Must fix; Z2 is met by the existing red test) plus: "does any
   change weaken the sandbox or CSP, or loosen the test just to turn it green?" Results below.

## Open questions

- #151: CI history of `test_g1_8_capability_map_pictures` on `auto/phases-7-10`. See Results (evidence).
- #152 Q1 answered by Gian 14 Dec 18:50: Option A, G18 is done with no code change. Q2: G17 is merged
  (PR #149, `20e4dea`); run the test once on the newest `auto/phases-7-10` and report.

## Results

Z1 baseline and final proof (no code changed, so both are the same run), 14 Dec, laptop:

| Batch | Pass | Fail | Skip / xpass |
|---|---|---|---|
| 1 `tests/ops` | 687 | 0 | 0 |
| 2 `test_da_a*` | 867 | 0 | 1 skip |
| 3 `test_da_[b-f]*` | 1036 | 0 | 2 xpass (the two CI-1 xfail map browser tests, they pass here) |
| 4 `test_da_[g-q]*` | 924 | 0 | 0 |
| 5 `test_da_[r-z]*` plus the 8 `test_db_tbl_da_*` files (the other glob parts match no file) | 1823 | 0 | 0 |

Ruff: All checks passed. Smoke check: passed (42 items). Charter map tests
(`test_da_charter_map_route.py`, `test_da_arch_map_browser.py`): 8 passed. Step 2 console/network
capture: not done separately; the test's own `errors == []` assertion passed (no console errors).
Step 3 hand check: the test clicks Open and sees the " > " crumb, so the scripted run passes;
Gian's by-hand confirmation is still wanted (G18-3).

**Cause (G18-1): not found. The red did not reproduce at bcc2677 on the laptop.** No code was
changed, so Upgrade I's sandbox and CSP are untouched (G18-4).

**Evidence for "not reproducible" (Gian's answer on #152, 14 Dec 18:50, Option A):** the test passes
alone, in its own file and in batch 2 on the laptop; CI at `20e4dea` (G17 merge) is green. CI at
`bcc2677` was red on a different test (#151). G18-1 is closed as not reproducible. Watch row P46 in
`specs/parked-items.md`. Final run on the newest `auto/phases-7-10`: see the line below (filled in by the builder).
**Final run (builder, 14 Dec, after merging `origin/auto/phases-7-10` at 20e4dea):**
`pytest tests/test_da_admin_screens_browser.py -k capability_map_pictures` gives 1 passed, 7 deselected, 53 s.
No code changed, so no code review is needed.
