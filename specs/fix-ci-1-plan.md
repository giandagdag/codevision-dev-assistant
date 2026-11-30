# Fix CI-1 plan

Spec: `specs/fix-ci-1.md`. Branch `phase-fix-ci-1`. Builder does C1, C3, C4, C5, C6. C2 (ops files) is done by the project chat. Test and CI changes only; no Developer Assistant code changes.

## Steps

0. **Current phase.** Update "Current phase" in CLAUDE.md to Fix CI-1 (spec, plan, branch `phase-fix-ci-1`, PR into `auto/phases-7-10`; Upgrade H merged as PR #126). Stay under 6,000 bytes (a test checks it).

1. **C1 + C6, CI failure lines and limits.**
   - New `.github/scripts/ci_annotate.py` (standard library only: `xml.etree`, `sys`). Reads the JUnit file. For each failed or errored testcase (max 10) it prints one line `::error title=<test id>::<first 3 lines of the message>`. The test id is the `classname` with dots turned to `/` plus `.py::` plus `name` (`tests.test_x` + `test_y` gives `tests/test_x.py::test_y`). In the title `%`, CR, LF, `:` and `,` are escaped (`%25 %0D %0A %3A %2C`); in the message `%`, CR and LF are escaped, so the lines stay in one annotation. `ci-junit.xml` goes into `.gitignore`. Then "N more failed" when over 10, then the pytest totals line built from the `<testsuite>` counts ("1 failed, 4886 passed, 3 skipped"). Missing or unreadable file: print one line and exit 0 (never hide the real failure).
   - `ci.yml`: pytest becomes `python -m pytest --junitxml=ci-junit.xml --durations=15`; new step after Tests with `if: failure()` running `python .github/scripts/ci_annotate.py ci-junit.xml`; `timeout-minutes: 30`. The later ruff and smoke steps keep running as before (they are skipped after a red test, same as today).
   - Test: `tests/test_da_ci_annotate.py` runs the script by subprocess (`sys.executable`) on a made-up JUnit file (with a test id that has `::`) (2 failures, 1 error, 1 pass; and a file with 12 failures) and checks the printed lines (test id, first 3 lines only, "2 more failed", totals line, missing file). Also checks `ci.yml` text holds `--junitxml`, `--durations=15`, `timeout-minutes: 30`, `if: failure()` (CI-5).
   - Proof: pytest on that test file. CI-1 itself is proven by the pushed run (cannot fail on purpose; the chief checks the annotations step appears in the job).
2. **C3 + C4, one safe map wait and steadier pages.**
   - `tests/da_browser.py`: add `wait_for_map_ready(page, min_nodes=1, timeout=20000)` with a null-safe predicate wrapped in try/catch that never throws. Keep `wait_for_tap_hook`. Keep `--disable-dev-shm-usage` in `_chromium()`.
   - Replace every initial `wait_for_function` on `_cyreg` in `test_da_capability_map_browser.py` (3 tests) and `test_da_admin_screens_browser.py` (G1-8 and G2-4) with `wait_for_map_ready`. Later waits that check faded or level counts keep their own null-safe check but run only after the ready wait.
   - `make_live_page` and `make_page` close pages then contexts in a `try/finally` on teardown; the per-size map tests close each page and then `page.context` in a `finally` (a fresh page per size already exists).
   - Later waits and evaluates run only after the ready wait; the `cy = "..._cyreg.cy"` constants move below it.
   - Test: `tests/test_da_map_wait_rule.py` (CI-3). For each map test function in the two files, the first use of `_cyreg` or `BOXES_JS` must come after the `wait_for_map_ready(` call, and the call must exist. Shown failing on today's code, then passing. Browser tests run on the laptop (skip if no browser).
3. **C5, un-park.**
   - Remove xfail marks on G9-c (`test_click_on_empty_space_clears_the_focus`), G10-b (`test_da_refine_e2e.py:63`), G10-c (`test_g2_4_dense_capability_picture`), G11-b (`test_g11_17_...`; the mark is on both G9-c and G11-b tests). Update the four rows in `specs/parked-items.md` to "Done in Fix CI-1" (or keep with failure text for any test that fails).
   - Open the PR first. Run CI 3 times: the push run, then 2 empty commits (so the push and pull_request runs both repeat). The builder reads each result from the public annotations API (`gh api` on the commit's check-runs). Any test that fails even once gets its xfail back, and the failure text goes in `specs/parked-items.md`; that new commit needs one more green run, noted in the PR body. The 3 results are written in the table below.
   - The 4 marks: `test_da_capability_map_browser.py:136` and `:163` (G11-b), `test_da_admin_screens_browser.py:168` (G10-c), `test_da_refine_e2e.py:63` (G10-b). The G9-c row is already done.

## Result of 3 CI runs (C5)

| Run | Push run | pull_request run | Failed tests |
|---|---|---|---|
| 0 (before fixes, commit 1ad0706) | success (46352807912) | failure (46352819722) | workspace_e2e rescan, refine_e2e 8_42, map g11_17 (fixed or parked in 6befc4a) |
| 1 (commit 6befc4a) | success (46356339286) | success (46356343996) | none |
| 2 (commit 389df15) | success (46358095333) | success (46358103167) | none |
| 3 (commit d53c5a2) | success (46360149923) | success (46360157364) | none |

## Done checks

Full pytest, `ruff check .` and the smoke check pass on the laptop. Then code review.

## Not done here

C2 (`ops/ci_failures.py`, chief rule): the chat applies it; the chief proves CI-2 on one red and one green run before merging. Test speed work. Automatic retries.
