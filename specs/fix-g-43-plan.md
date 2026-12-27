# Fix G43 plan: two slow test spots (tests only)

Spec: `specs/fix-g-43.md` (v1.0, approved 26 Dec). Branch `phase-g-fix-43`, cut from `origin/main` at 588b4f7 (the merge of G44, PR #238).
Three steps, commit subjects "G43 step N". The PR goes into `main`; the chief merges. No new library, no app change.

## Checks at branch start

**Green before the start (Z1).** The last merged PR is #238 (`phase-g-fix-44`). `ops/ci_failures.py phase-g-fix-44` at 1f54f7b: pull_request run 52149618423 success, push run 52149598277 success (1 FLAKY line). No laptop baseline is needed.

**Screens (spec section 3).** The list is empty and stays empty: no file in `src/` is part of this fix.

**Spec facts checked against the code.** The 16 tests, the 8 test names, the six `emit('tap')` places and the two `xfail` marks are all where the spec says, at the same line numbers.

**Times before, laptop, 28 Dec:**

| Command | Result | Time |
|---|---|---|
| `pytest tests/test_da_smoke_check.py --durations=0 -vv` | 16 passed | 290 seconds. Each of the 8 tests: 23 to 24 seconds |
| `pytest tests/test_da_capability_map_browser.py tests/test_da_admin_screens_browser.py --durations=0 -vv` | 9 passed, 2 xpassed | 310 seconds. `test_g11_17` 120, `test_click_on_empty_space` 48, `test_g2_4` 31, `test_g1_8` 26 |

The smoke check file is slower today than the 240 seconds of the spec. After the change it still runs the smoke check 5 times (one shared, one in the database test, two in the "twice" test, one in the "whatever the provider" test), so about 120 seconds are expected.

## Question for Gian, #240: ANSWERED, option A as corrected (28 Dec)

Criterion G43-6 says only `tests/` and `specs/` change. The house rules ask for a new "Current phase" line in `CLAUDE.md` as the first plan step. Both cannot be true.
- A (recommended): only the Current phase lines of `CLAUDE.md` change (G43 in progress, G44 merged), as the one exception to G43-6.
- B: follow G43-6 to the letter; `CLAUDE.md` stays as it is, and the next fix updates it.

`APP_VERSION` stays "G44" in both cases, so nothing in `src/` changes: `test_da_g41_set.py:213` compares it with the **highest** fix number listed, and that is still G44. The first text of #240 said it had to become G43. That was wrong; a comment on #240 corrects it.

Until the answer, `CLAUDE.md` stays as it is, because the approved spec forbids the change. Everything else goes on. If Gian chooses A, the change goes into step 3, with `test_da_g41_set.py` and `tests/ops/test_ops_status.py` (it holds the size test and the count of the lines).

## B2: the search

All `evaluate`, `evaluate_handle`, `_cyreg`, `MAP_CY` and `emit(` places in `tests/` were read. Only the six places of B1 give a cytoscape object back. The others are fine:
- `test_da_g31_map_browser.py:57` has the braces already.
- `test_da_admin_screens_browser.py:165`, `:194` read a number. `BOXES_JS` gives plain boxes and numbers.
- The waits (`wait_for_function`) give true or false.
- `test_da_map_wait_rule.py`, `test_da_g1_fixes.py`, `test_da_capability_map_page.py` and `test_da_capability_map.py` name cytoscape but call no `evaluate`.

## Callers

| Changed piece | Used at | Needs a change |
|---|---|---|
| New fixture `fake_run` in `test_da_smoke_check.py` | the 8 tests of that file only; no other file imports it | no |
| `check_levels_g11_17`, `check_empty_click` | only in `test_da_capability_map_browser.py:157`, `:185` | no |
| The two files read as text | `test_da_map_wait_rule.py:7` checks that a map test waits before it touches the map | no: the waits stay; it is run in step 2 |
| `OUT`, `live`, `BOXES_JS`, `close_page`, `overlap` | `test_da_admin_catalog_look_browser.py:10`, `test_da_g31_map_browser.py:20` | no: not changed |

## Touch list (Z3)

| Step | Files |
|---|---|
| 1 | `specs/fix-g-43.md`, this plan, `tests/test_da_smoke_check.py` |
| 2 | `tests/test_da_capability_map_browser.py`, `tests/test_da_admin_screens_browser.py`, `specs/parked-items.md`, this plan |
| 3 | this plan; `specs/parked-items.md` (CI-1a, CI-1b); findings of the review; `tests/test_da_capability_map_browser.py` only if B4 fires; `CLAUDE.md` only if #240 is answered with A |

**Not in any commit:** `docs/*.png` that older browser tests rewrite, `ops/work_queue.json`, the stray `specs/parked-items.md.add`.

## Steps

1. **Part A.** One list in the file, `_KEPT_RUN`, and a normal per-test fixture `fake_run(make_settings, capsys)`. On first use it runs the smoke check and keeps the pair (exit code, text). It adds the pair to the list only after the run came back, so a run that raises is not kept (A3). The 8 tests start with `exit_code, output = fake_run`; their assert lines do not change. The tests of A4 are not touched. Proof:
   - the file gives 16 passed, with the time (G43-1, G43-4), and the diff removes no `assert` line;
   - each of the 8 tests run alone passes (G43-3);
   - by hand, not committed: one wrong line in the text of `src/da_smoke_check.py`: only the test that reads it fails (G43-2). Then the file goes back, checked with `git diff --stat`;
   - by hand, not committed: the first run raises an error: that test alone gives an error and the next ones pass (A3).
2. **Part B.** The full form `() => { ...; }` at the six places (two of them have no `() =>` today, and braces alone could still give the object back), both `xfail` marks away. Proof: the map files, `test_da_map_wait_rule.py` and `test_da_g31_map_browser.py` pass, with the times; the map tests pass 5 times in a row (G43-5); GitHub is green. A "red first" test is not possible here: the fault is slowness, so the times before and after are the proof. `specs/parked-items.md`: G31-b is closed. CI-1a and CI-1b are closed in step 3, when the GitHub run of this step shows no "Target crashed". One clean run is weak proof (the crash came and went), so the runs of the later pushes and of the PR are looked at too. A browser test that fails gets one silent second try (`tests/da_browser_retry.py`) and then shows only as FLAKY in a green run. So a laptop run counts among the 5 only without a FLAKY line, and on GitHub the names behind a FLAKY count are read before the two rows are closed. If one of the two tests is FLAKY there, its first error is not known: its row stays open with the run number, and the mark comes back only for a proven "Target crashed" (B4).
3. **Checks, code review, PR.** The 5 test batches once (a second time only when a test changed after them), ruff, the smoke check, the green GitHub run, `git diff --stat origin/main...HEAD` (G43-6; without `...HEAD` the list also shows files on the laptop that are not committed; `CLAUDE.md` is the only allowed exception, and only with answer A), code review (max 3 rounds), the PR.

After steps 1 and 2: the tests of the step, `ruff check .`, the smoke check, commit, push.

## Results

**Plan review round 1:** 1 Must fix (the wrong fact in #240, the app version), 2 Should fix (the touch list of step 3 had no place for the answer of #240 and for the parked items), 4 FYI. All handled above.
**Plan review round 2:** APPROVE, 0 Must fix. 1 Should fix (the silent second try of browser tests) and 1 FYI (the exception in the G43-6 check), handled above.

**Step 1, Part A (28 Dec, laptop).**
- G43-1, G43-4: `pytest tests/test_da_smoke_check.py`: 16 passed in 123 seconds. Before: 290 seconds, so 167 seconds less. The diff removes no `assert` line.
- G43-2, by hand: item 5 in `src/da_smoke_check.py` got a wrong text. 1 failed (`test_fake_provider_prints_the_four_rulebook_items`), 15 passed. The file is back as it was: `git diff --stat -- src` is empty.
- A3, by hand: the first use of the fixture raised an error. 1 error (the first test), the 7 others passed. The extra lines are out again.
- G43-3: each of the 8 tests was run alone, in 8 commands: 1 passed each time, about 25 seconds each.
- `ruff check .`: all checks passed. Smoke check: "Smoke check passed."

**Step 2, Part B (28 Dec, laptop).**
- The two map files with their three neighbours (`test_da_map_wait_rule.py`, `test_da_g31_map_browser.py`, `test_da_admin_catalog_look_browser.py`): 15 passed, no FLAKY line.

| Test | Before | After |
|---|---|---|
| `test_g11_17_levels_2_and_3_...` | 120 seconds | 7 seconds |
| `test_click_on_empty_space_clears_the_focus` | 48 seconds | 2 seconds |
| `test_g2_4_dense_capability_picture` | 31 seconds | 3 seconds |
| `test_g1_8_capability_map_pictures` | 26 seconds | 4 seconds |
| The two map files together | 310 seconds | 85 seconds |

- G43-5: the two files 5 times in a row, without an `xfail` mark: 11 passed each time (85, 116, 85, 84 and 85 seconds), no FLAKY line.
- The 116 seconds of the second run come from one setup of 30 seconds, in `test_g4_15_...`. That test sends no map event and this fix does not change it. The cause was not looked for; it did not come back in the three runs after it.
- `ruff check .`: all checks passed. Smoke check: "Smoke check passed."

**Step 3, GitHub.** Push run 52163301687 on 3bf48df: green, no failure line, no FLAKY line from `ops/ci_failures.py`. That tool also shows nothing when it cannot read the FLAKY notes, and a worker may not read them another way, so this is good but not perfect proof. CI-1a and CI-1b are closed in `specs/parked-items.md`; the PR run is looked at too (B4 still applies).

**Step 3, full run 1, 28 Dec, laptop, on 3bf48df.** Batches 4 and 5 were split by letter, because they do not fit in one command. `tests/test_[!d]*.py` and `tests/test_da[!_]*.py` match no file, so they were left out.

| Batch | Passed | Skipped |
|---|---|---|
| `tests/ops` | 774 | 0 |
| `test_da_a*` | 931 | 1 |
| `test_da_[b-f]*` | 1070 | 0 |
| `test_da_g[12]*` | 827 | 0 |
| `test_da_g3*` | 965 | 71 |
| the other `test_da_g*`, and `test_da_[h-q]*` | 1474 | 0 |
| `test_da_[r-s]*` | 1109 | 0 |
| `test_da_[t-z]*` and `test_db*` | 741 | 0 |
| **Total** | **7891** | **72** |

0 failed, no FLAKY line. The last run of G44 had 7889 passed, 2 "xpassed" and 72 skipped: the same 7891 tests, and the two are now normal passes.

**G43-6:** `git diff --stat origin/main...HEAD` lists three files in `specs/` and three in `tests/`, nothing else.

**Code review round 1, on be12ae1: PASS, 0 Must fix, 0 Should fix, 2 FYI.** No round 2.
- FYI: one green GitHub run is weak proof that the browser crash is gone. The runs of the later pushes and of the PR are read before the merge.
- FYI: #240 had no answer at that time. See the next part.

**Answer of #240 (28 Dec): option A as corrected.** Only the three Current phase lines of `CLAUDE.md` changed: G43 in progress, G44 and G42 merged, G41 removed (at most 2 merged fixes). `APP_VERSION` stays "G44". This is the one allowed exception to G43-6.
- `pytest tests/ops tests/test_da_g41_set.py`, which holds every test file that names `CLAUDE.md`: 905 passed.
- `ruff check .`: all checks passed. Smoke check: "Smoke check passed."
- This change came after code review round 1, so the reviewer has not seen it.

No second full run on the laptop: no test and no source file changed after run 1. GitHub runs the whole suite on this push.

